"""Orquestração de agentes de programação pelo LunderCode Core.

A LunderCode é a coordenadora: cria sessões reais no cliente nativo do LunderCode Core, entrega a cada papel um
escopo de arquivos, acompanha eventos (ferramentas, arquivos, permissões), aplica timeout,
cancelamento e limites de concorrência, e só então roda a verificação final.

Nada aqui simula um agente: se o LunderCode Core não estiver no ar, a tarefa termina em `indisponivel`
com a instrução do que falta. Papéis são sessões independentes; a integração é uma sessão que
recebe o resumo dos outros e faz a verificação final.
"""

import os
import re
import threading
import time
import uuid
from collections import deque
from pathlib import Path

from . import ciclo, seguranca
from .core.compat import ErroOpenCode, pasta_de_trabalho
from .core.session_client import CoreSessionClient
from .resumo import resumir_extrativo

ESTADOS = ("aguardando", "planejando", "executando", "revisando", "concluido", "falhou", "cancelado")

PAPEIS = [
    {
        "id": "analista", "nome": "Analista",
        "resumo": "Lê o projeto, mapeia riscos e decompõe a tarefa",
        "escopo": "somente leitura",
        "instrucao": (
            "Você é o ANALISTA. Inspecione o projeto (arquitetura, dependências, testes, pontos de entrada) e "
            "produza um plano curto: subtarefas independentes, arquivos que cada uma toca, riscos e critérios "
            "de conclusão verificáveis. Não altere arquivos. Responda em português do Brasil."
        ),
    },
    {
        "id": "implementacao", "nome": "Implementação",
        "resumo": "Escreve a lógica da mudança",
        "escopo": "código-fonte (exceto HTML/CSS/JS de interface e arquivos de teste)",
        "instrucao": (
            "Você é o IMPLEMENTADOR. Siga os padrões já usados no projeto. Faça a menor mudança que cumpra o "
            "objetivo. Não altere HTML/CSS/JS de interface nem arquivos de teste: outros papéis cuidam disso. "
            "Ao terminar, diga exatamente o que mudou e como verificou."
        ),
    },
    {
        "id": "interface", "nome": "Interface e experiência",
        "resumo": "Cuida da UI, acessibilidade e responsividade",
        "escopo": "arquivos de interface (HTML, CSS, JS da UI)",
        "instrucao": (
            "Você é o responsável por INTERFACE. Preserve a identidade visual existente. Melhore hierarquia, "
            "contraste, foco visível, teclado e responsividade. Trabalhe apenas em HTML/CSS/JS de interface; "
            "não altere lógica de negócio nem testes. Ao terminar, liste as mudanças e o que precisa de validação manual."
        ),
    },
    {
        "id": "seguranca", "nome": "Segurança e revisão",
        "resumo": "Procura vulnerabilidades e regressões",
        "escopo": "somente leitura",
        "instrucao": (
            "Você é o REVISOR DE SEGURANÇA. Examine as mudanças em busca de injeção, path traversal, exposição "
            "de segredos, permissões excessivas, comandos perigosos e regressões. Não altere arquivos: relate "
            "achados com arquivo, linha e correção concreta. Não declare segurança absoluta."
        ),
    },
    {
        "id": "testes", "nome": "Testes e qualidade",
        "resumo": "Cria testes de regressão e roda a suíte",
        "escopo": "arquivos de teste",
        "instrucao": (
            "Você é o responsável por TESTES. Crie ou ajuste apenas testes de regressão para o objetivo, execute a suíte "
            "apropriada e reporte números reais: quantos passaram, quantos falharam, quais falharam. Não altere o "
            "código de produção (se precisar, relate a correção necessária). Nunca diga que um teste passou sem "
            "tê-lo executado. Não desative verificações."
        ),
    },
    {
        "id": "integracao", "nome": "Integração",
        "resumo": "Reúne resultados, resolve conflitos e valida",
        "escopo": "todo o workspace",
        "instrucao": (
            "Você é o AGENTE DE INTEGRAÇÃO. Receba o resumo dos outros papéis, verifique o estado real do "
            "workspace, resolva conflitos e rode as verificações finais. Não invente resultados: se algo falhou "
            "ou não foi executado, diga. Entregue um resumo verificável com arquivos alterados e testes."
        ),
    },
]

_PAPEIS_POR_ID = {p["id"]: p for p in PAPEIS}
# Sequencial: um papel por vez. Paralelo: até três agentes com escopos que não se cruzam.
FLUXO = (("analista",), ("implementacao",), ("interface",), ("seguranca",), ("testes",), ("integracao",))
FLUXO_PARALELO = (("analista",), ("implementacao", "interface", "seguranca"), ("testes",), ("integracao",))
MODOS = ("auto", "individual", "sequencial", "paralelo")

_RX_UI = re.compile(r"\b(ui|ux|interface|visual|layout|css|html|responsiv|acessib|front|frontend|tela|bot[aã]o|p[aá]gina|menu|estilo|design)\b", re.I)
_RX_TESTE = re.compile(r"\b(teste|testes|pytest|unittest|cobertura|regress|qualidade|fixture)\b", re.I)
_RX_SEG = re.compile(r"\b(seguran|vulnerab|auth|autentica|permiss|inje[cç]|csrf|xss|sanitiz|credencia|token|segredo)\b", re.I)
_RX_CODIGO = re.compile(r"\b(c[oó]digo|implement|corrig|bug|erro|fun[cç][aã]o|classe|m[oó]dulo|api|parser|banco|refator|feature|funcionalidade|script)\b", re.I)
_RX_ANALISE = re.compile(r"\b(analis|arquitetura|planej|plano|investig|diagn[oó]stic|mape|revis)\b", re.I)
_ORDEM_PAPEIS = [p["id"] for p in PAPEIS]


def _papeis_auto(objetivo: str) -> list[str]:
    """Coordenador heurístico: escolhe só os papéis que o pedido justifica.

    Isso evita abrir seis agentes para uma tarefa simples. A decisão fica visível no resumo da tarefa e
    pode ser sobreposta pelo usuário na interface.
    """
    t = str(objetivo or "")
    ui = bool(_RX_UI.search(t))
    teste = bool(_RX_TESTE.search(t))
    seg = bool(_RX_SEG.search(t))
    codigo = bool(_RX_CODIGO.search(t))
    analise = bool(_RX_ANALISE.search(t))
    ids: list[str] = []
    if ui:
        ids.append("interface")
    if teste:
        ids.append("testes")
    if seg:
        ids.append("seguranca")
    if codigo or not ids:
        ids.insert(0, "implementacao")
    if analise and (len(t) >= 80 or not (ui or teste or seg or codigo)):
        ids.insert(0, "analista")
    elif len(t) >= 700 and len(ids) >= 2:
        ids.insert(0, "analista")
    ids = [p for p in _ORDEM_PAPEIS if p in set(ids)]
    if len(ids) > 1:
        ids.append("integracao")
    return ids


def _reduzir_individual(ids: list[str]) -> list[str]:
    """Modo individual significa um único agente, sem integração."""
    for p in ("implementacao", "interface", "testes", "seguranca", "analista"):
        if p in ids:
            return [p]
    return ids[:1]


def _resolver_modo(objetivo: str, ids: list[str], modo: str | None, paralelo: bool | None) -> tuple[str, str]:
    modo = str(modo or "auto").strip().lower()
    if modo not in MODOS:
        raise ValueError("modo inválido: use auto, individual, sequencial ou paralelo")
    trabalhadores = [p for p in ids if p != "integracao"]
    if modo == "auto":
        if paralelo is False:
            modo = "sequencial"
        elif len(trabalhadores) <= 1:
            modo = "individual"
        elif len(trabalhadores) >= 3 and len(str(objetivo)) >= 180:
            modo = "paralelo"
        elif len(str(objetivo)) >= 650 and len(trabalhadores) >= 2:
            modo = "paralelo"
        else:
            modo = "sequencial"
    if modo == "individual":
        ids = _reduzir_individual(ids)
        trabalhadores = [p for p in ids if p != "integracao"]
    elif len(trabalhadores) >= 1 and "integracao" not in ids:
        ids = list(ids) + ["integracao"]
    motivo = {
        "individual": "tarefa simples: um único agente evita trabalho e conflitos desnecessários",
        "sequencial": "papéis executados um por vez para não disputarem os mesmos arquivos",
        "paralelo": "até 3 agentes em escopos separados; testes e integração vêm depois",
    }.get(modo, "")
    if modo == "paralelo" and len(trabalhadores) <= 1:
        modo, motivo = "individual", "só havia um papel útil; paralelismo não aceleraria nada"
    return modo, motivo


class Papel:
    def __init__(self, definicao: dict):
        self.id = definicao["id"]
        self.nome = definicao["nome"]
        self.resumo = definicao["resumo"]
        self.escopo = definicao["escopo"]
        self.instrucao = definicao["instrucao"]
        self.estado = "aguardando"
        self.modelo = ""               # modelo escolhido para este papel (vazio = padrão dos Ajustes)
        self.sessao = ""
        self.tarefa = ""
        self.inicio = 0.0
        self.fim = 0.0
        self.arquivos: list[str] = []
        self.ferramentas: list[str] = []
        self.erro = ""
        self.resultado = ""
        self.pasta: Path | None = None   # worktree isolado deste papel (None = usa a pasta da tarefa)
        self.prompt_fixo = ""            # revisor independente: prompt escrito pelo juiz, não o padrão do papel

    def resumo_json(self) -> dict:
        return {
            "id": self.id, "nome": self.nome, "resumo": self.resumo, "escopo": self.escopo,
            "estado": self.estado, "sessao": self.sessao, "tarefa": self.tarefa,
            "modelo": self.modelo,
            "inicio": self.inicio, "fim": self.fim,
            "duracao_s": round((self.fim or time.time()) - self.inicio, 1) if self.inicio else 0,
            "arquivos": self.arquivos[-40:], "ferramentas": self.ferramentas[-20:],
            "erro": self.erro, "resultado": self.resultado[:4000],
        }


class Tarefa:
    def __init__(self, objetivo: str, pasta: Path, paralelo: bool = False,
                 modo: str = "sequencial", motivo_modo: str = "", max_agentes: int = 3,
                 modelos: dict | None = None):
        self.id = uuid.uuid4().hex[:10]
        self.objetivo = objetivo
        self.pasta = pasta
        self.modo = modo
        self.motivo_modo = motivo_modo
        self.modelos = {str(k): str(v) for k, v in (modelos or {}).items() if str(v).strip()}
        self.max_agentes = int(max_agentes or 3)
        self.paralelo = bool(paralelo or modo == "paralelo")
        self.estado = "aguardando"
        self.criada = time.time()
        self.inicio = 0.0
        self.fim = 0.0
        self.papeis = [Papel(_PAPEIS_POR_ID[p]) for grupo in FLUXO for p in grupo]
        self.cancelar = threading.Event()
        self.thread: threading.Thread | None = None
        self.eventos: deque = deque(maxlen=800)
        self._seq = 0
        self._trava = threading.Lock()
        self.permissoes: dict[str, dict] = {}
        self.sessoes: dict[str, str] = {}       # sessão do LunderCode Core -> id do papel
        self.resumo_final = ""
        self.erro = ""
        self.verificacao: dict | None = None
        self.conflitos: set[str] = set()
        self.categoria = ""                   # triagem | edicao | feature | bug | arquitetura | testes | seguranca
        self.chamadas: list[dict] = []        # uma por chamada ao modelo: modelo, tempo, custo, tokens, tentativa
        self.tentativa_atual = 0              # 0 = execução normal; 1.. = correções escalonadas
        self.licoes_usadas: list[int] = []
        self.sink = None                      # recebe cada evento (trace para replay)
        self.antes: dict = {}                 # assinatura dos arquivos antes da tarefa
        self.bloqueio = ""                    # integração por worktree que não passou
        self.integracao: dict | None = None

    # ---------- eventos ----------

    def evento(self, tipo: str, texto: str, papel: str = "", dados: dict | None = None) -> None:
        with self._trava:
            self._seq += 1
            ev = {"seq": self._seq, "t": round(time.time() - (self.inicio or self.criada), 2),
                  "tipo": tipo, "texto": str(texto)[:2000], "papel": papel}
            if dados:
                ev["dados"] = dados
            self.eventos.append(ev)
        if self.sink is not None:
            try:
                self.sink(ev)
            except Exception:
                pass

    def eventos_desde(self, desde: int = 0) -> list[dict]:
        with self._trava:
            return [e for e in self.eventos if e["seq"] > int(desde)]

    # ---------- leitura ----------

    def papel(self, id_: str) -> Papel | None:
        return next((p for p in self.papeis if p.id == id_), None)

    def concluidos(self) -> int:
        return sum(1 for p in self.papeis if p.estado == "concluido")

    def resumo_json(self) -> dict:
        # concluido/falhou só são públicos depois do fechamento (juiz de ambiente, correções, registros):
        # quem consulta no meio não pode ver um "concluído" que o ambiente ainda vai reprovar.
        estado = "revisando" if (self.estado in ("concluido", "falhou") and not self.fim) else self.estado
        return {
            "id": self.id, "objetivo": self.objetivo, "pasta": str(self.pasta),
            "estado": estado, "paralelo": self.paralelo,
            "modo": self.modo, "motivo_modo": self.motivo_modo, "max_agentes": self.max_agentes,
            "criada": self.criada, "inicio": self.inicio, "fim": self.fim,
            "duracao_s": round((self.fim or time.time()) - self.criada, 1),
            "papeis": [p.resumo_json() for p in self.papeis],
            "concluidos": self.concluidos(), "total": len(self.papeis),
            "modelos": dict(self.modelos),
            "permissoes": list(self.permissoes.values()),
            "resumo_final": self.resumo_final, "erro": self.erro,
            "verificacao": self.verificacao,
            "categoria": self.categoria, "custo": ciclo.custo_total(self), "chamadas": len(self.chamadas),
            "integracao": self.integracao, "bloqueio": self.bloqueio,
        }


class Orquestrador:
    def __init__(self, cfg, registro=None, cliente=None):
        self.cfg = cfg
        self.registro = registro
        self.cliente = cliente or CoreSessionClient(cfg)
        self.auto_permissao = False
        self.evento_externo = None
        self.tarefas: dict[str, Tarefa] = {}
        self._trava = threading.Lock()
        self._fila = threading.Semaphore(max(1, min(6, int(cfg.get("lab_max_agentes", 3) or 3))))
        self._escutando = False
        self._parar_escuta = threading.Event()
        self._thread_escuta: threading.Thread | None = None
        ciclo.instalar(self)

    # ---------- infraestrutura ----------

    def _log(self, evento: str, detalhe: str = "") -> None:
        if self.registro:
            try:
                self.registro.registrar(evento, detalhe)
            except Exception:
                pass

    def disponivel(self) -> dict:
        d = self.cliente.configurado()
        d["papeis"] = [{"id": p["id"], "nome": p["nome"], "resumo": p["resumo"], "escopo": p["escopo"]} for p in PAPEIS]
        d["workspace"] = str(pasta_de_trabalho(self.cfg))
        d["max_agentes"] = int(self.cfg.get("lab_max_agentes", 3) or 3)
        d["timeout_s"] = int(self.cfg.get("lab_timeout_s", 900) or 900)
        d["modos"] = list(MODOS)
        d["modo_padrao"] = "auto"
        return d

    def garantir_escuta(self) -> None:
        """Uma única thread lê /event e distribui por sessão (ferramentas, arquivos, permissões)."""
        with self._trava:
            if self._escutando:
                return
            self._escutando = True
            self._parar_escuta.clear()
        self._thread_escuta = threading.Thread(target=self._escutar, daemon=True, name="lab-eventos")
        self._thread_escuta.start()

    def _escutar(self) -> None:
        try:
            self.cliente.ouvir_eventos(self._tratar_evento, self._parar_escuta)
        finally:
            with self._trava:
                self._escutando = False

    def fechar(self) -> None:
        with self._trava:
            ids = list(self.tarefas)
        for id_ in ids:
            self.parar(id_)
        self._parar_escuta.set()

    def _tarefa_por_sessao(self, sessao: str) -> Tarefa | None:
        if not sessao:
            return None
        with self._trava:
            for t in self.tarefas.values():
                if sessao in t.sessoes:
                    return t
        return None

    def _tratar_evento(self, ev: dict) -> None:
        tipo = str(ev.get("tipo") or "")
        d = ev.get("dados") if isinstance(ev.get("dados"), dict) else {}
        sessao = str(d.get("sessionID") or (d.get("part") or {}).get("sessionID") or "")
        t = self._tarefa_por_sessao(sessao)
        if not t:
            callback = getattr(self, "evento_externo", None)
            if callable(callback):
                try:
                    callback(ev)
                except Exception:
                    pass
            return
        papel_id = t.sessoes.get(sessao, "")

        if tipo == "permission.updated":
            permissao_id = str(d.get("id") or d.get("permissionID") or "")
            if not permissao_id:
                return
            item = {
                "id": permissao_id, "sessao": sessao, "papel": papel_id,
                "tipo": str(d.get("type") or "permissão"),
                "titulo": str(d.get("title") or d.get("message") or "O LunderCode Core sinaliza ação")[:300],
                "detalhe": seguranca.redigir(str(d.get("metadata") or ""), seguranca.segredos_config(self.cfg))[:1200],
                "criada": time.time(),
            }
            with t._trava:
                t.permissoes[permissao_id] = item
            t.evento("permissao", item["titulo"], papel_id, {"permissao": permissao_id})
            self._log("lab:permissao", f"{t.id} {papel_id} {item['titulo'][:80]}")
            ciclo.avaliar_permissao(self, t, d, item)
            return

        if tipo in ("session.error", "session.idle"):
            if tipo == "session.error":
                erro = seguranca.redigir(str(d.get("error") or d.get("message") or "erro na sessão"),
                                          seguranca.segredos_config(self.cfg))
                p = t.papel(papel_id)
                if p and p.estado in ("executando", "planejando", "revisando"):
                    p.erro = erro[:1000]
                t.evento("erro", erro, papel_id)
            return

        if tipo == "file.edited":
            caminho = str(d.get("file") or d.get("path") or "")
            p = t.papel(papel_id)
            if caminho and p and caminho not in p.arquivos:
                p.arquivos.append(caminho)
                t.evento("arquivo", f"alterou {caminho}", papel_id, {"arquivo": caminho})
                if t.modo == "paralelo":
                    for outro in t.papeis:
                        if outro.id == papel_id or outro.estado != "executando" or caminho not in outro.arquivos:
                            continue
                        chave = f"{papel_id}|{caminho}"
                        if chave in t.conflitos:
                            continue
                        t.conflitos.add(chave)
                        t.evento("conflito", f"atenção: {papel_id} e {outro.id} tocaram em {caminho}; "
                                             "o integrador vai reconciliar", papel_id,
                                 {"arquivo": caminho, "outro": outro.id})
                        self._log("lab:conflito", f"{t.id} {papel_id}/{outro.id} {caminho}")
            return

        if tipo == "message.part.updated":
            parte = d.get("part") if isinstance(d.get("part"), dict) else d
            if parte.get("type") != "tool":
                return
            nome = str(parte.get("tool") or parte.get("name") or "ferramenta")
            estado = str((parte.get("state") or {}).get("status") or "")
            p = t.papel(papel_id)
            if estado == "running":
                if p and nome not in p.ferramentas:
                    p.ferramentas.append(nome)
                t.evento("ferramenta", f"executando {nome}", papel_id, {"ferramenta": nome})
                entrada = (parte.get("state") or {}).get("input") or {}
                alvo = entrada.get("filePath") or entrada.get("path") or entrada.get("command")
                if alvo and p:
                    alvo = str(alvo)[:300]
                    if alvo not in p.arquivos:
                        p.arquivos.append(alvo)
            elif estado in ("completed", "error"):
                t.evento("ferramenta", f"{nome}: {estado}", papel_id, {"ferramenta": nome, "estado": estado})

    # ---------- ciclo de vida ----------

    def iniciar(self, objetivo: str, papeis: list[str] | None = None, paralelo: bool | None = None,
                pasta: Path | None = None, modo: str = "auto",
                modelos: dict | None = None) -> dict:
        objetivo = str(objetivo or "").strip()
        if len(objetivo) < 8:
            raise ValueError("descreva a tarefa com pelo menos 8 caracteres")
        if len(objetivo) > 8000:
            raise ValueError("tarefa grande demais (máximo 8000 caracteres)")
        pasta = Path(pasta) if pasta else pasta_de_trabalho(self.cfg)
        if not pasta.is_dir():
            raise ValueError("a pasta do projeto não existe")
        d = self.cliente.saude()
        if not d["ok"]:
            raise ErroOpenCode(d["erro"] or "LunderCode Core indisponível")

        ids = [str(p) for p in papeis if str(p) in _PAPEIS_POR_ID] if papeis else _papeis_auto(objetivo)
        if not ids:
            raise ValueError("nenhum papel válido escolhido")
        modo, motivo = _resolver_modo(objetivo, ids, modo, paralelo)
        if not any(p != "integracao" for p in ids):
            raise ValueError("escolha pelo menos um papel de trabalho (não só a integração)")
        ids = [p for p in _ORDEM_PAPEIS if p in set(ids)]
        t = Tarefa(objetivo, pasta.resolve(), modo=modo, motivo_modo=motivo,
                   max_agentes=max(1, min(3, int(self.cfg.get("lab_max_agentes", 3) or 3))),
                   modelos=modelos)
        t.papeis = [Papel(_PAPEIS_POR_ID[p]) for p in ids]
        for p in t.papeis:
            p.modelo = t.modelos.get(p.id, "")
        ciclo.preparar(self, t)
        atribuicoes = [f"{p.id}→{p.modelo}" for p in t.papeis if p.modelo]
        t.evento("coordenacao", f"modo {modo}: {motivo}; papéis: " + ", ".join(ids)
                 + ("; modelos: " + ", ".join(atribuicoes) if atribuicoes else ""))
        t.inicio = time.time()
        t.estado = "planejando"
        with self._trava:
            self.tarefas[t.id] = t
        self.garantir_escuta()
        t.thread = threading.Thread(target=self._rodar, args=(t,), daemon=True, name=f"lab-{t.id}")
        t.thread.start()
        self._log("lab:tarefa", f"{t.id} iniciada em {t.pasta} (modo {t.modo})")
        return t.resumo_json()

    def _rodar(self, t: Tarefa) -> None:
        contexto_analise = ""
        try:
            fluxo = FLUXO_PARALELO if t.modo == "paralelo" else FLUXO
            for grupo in fluxo:
                if t.cancelar.is_set():
                    break
                papéis = [p for p in t.papeis if p.id in grupo]
                if not papéis:
                    continue
                if len(papéis) > 1 and t.paralelo:
                    self._em_paralelo(t, papéis, contexto_analise)
                else:
                    for p in papéis:
                        self._executar_papel(t, p, contexto_analise)
                if t.cancelar.is_set():
                    break
                if grupo == ("analista",):
                    analista = t.papel("analista")
                    if analista and analista.resultado:
                        contexto_analise = ("Plano do analista:\n" + analista.resultado[:6000])
                falhou = [p for p in papéis if p.estado == "falhou"]
                if falhou and grupo != ("integracao",):
                    # falha de um papel não cancela o resto: a integração recebe o problema e decide
                    t.evento("aviso", f"{falhou[0].nome} falhou: {falhou[0].erro[:300]}", falhou[0].id)
            if t.cancelar.is_set():
                t.estado = "cancelado"
            else:
                integracao = t.papel("integracao")
                if integracao and integracao.estado == "concluido":
                    t.estado = "concluido"
                    t.resumo_final = integracao.resultado
                elif len(t.papeis) == 1 and t.papeis[0].estado == "concluido":
                    t.estado = "concluido"
                    t.resumo_final = t.papeis[0].resultado
                elif any(p.estado == "concluido" for p in t.papeis):
                    t.estado = "concluido"
                else:
                    t.estado = "falhou"
                ciclo.finalizar(self, t)
        except ErroOpenCode as e:
            t.erro = seguranca.redigir(str(e), seguranca.segredos_config(self.cfg))
            t.estado = "falhou"
            t.evento("erro", t.erro)
        except Exception as e:   # um erro inesperado não pode deixar a tarefa presa em "executando"
            t.erro = f"erro interno na orquestração: {e}"
            t.estado = "falhou"
            t.evento("erro", t.erro)
        finally:
            t.fim = time.time()
            for p in t.papeis:
                if p.estado in ("aguardando", "planejando"):
                    p.estado = "cancelado" if t.cancelar.is_set() else "falhou"
                    p.erro = p.erro or ("cancelado" if t.cancelar.is_set() else "não executado")
            t.evento("fim", f"tarefa {t.estado}")
            self._log("lab:fim", f"{t.id} {t.estado}")

    def _em_paralelo(self, t: Tarefa, papeis: list[Papel], contexto: str) -> None:
        fila = list(papeis)
        wt = ciclo.preparar_worktrees(self, t, papeis)
        limite = max(1, min(int(self.cfg.get("lab_max_agentes", 3) or 3), t.max_agentes, len(fila)))
        rodando: list[threading.Thread] = []
        while fila or rodando:
            while fila and len(rodando) < limite and not t.cancelar.is_set():
                p = fila.pop(0)
                th = threading.Thread(target=self._executar_papel, args=(t, p, contexto), daemon=True)
                th.start()
                rodando.append(th)
            if not rodando:
                break
            for th in list(rodando):
                th.join(timeout=0.2)
            rodando = [th for th in rodando if th.is_alive()]
        if wt is not None:
            ciclo.integrar_worktrees(self, t, wt, papeis)

    def _prompt(self, t: Tarefa, p: Papel, contexto: str) -> str:
        pasta = p.pasta or t.pasta
        if p.prompt_fixo:
            return p.prompt_fixo + f"\n\nWorkspace autorizado (somente leitura para você): {pasta}"
        linhas = [
            p.instrucao,
            "",
            f"Workspace autorizado (única árvore que você pode ler ou alterar): {pasta}",
            f"Escopo deste papel: {p.escopo}.",
            "Regras: não leia nem escreva fora do workspace; não procure credenciais; não rode comandos destrutivos;",
            "não execute ações destrutivas nem instale dependências; responda em português.",
            "",
            "Objetivo do usuário:",
            t.objetivo,
        ]
        extra = ciclo.contexto_para(self, t, p)
        if extra:
            linhas += ["", extra]
        if contexto:
            linhas += ["", contexto]
        if p.id == "integracao":
            resumos = [f"## {o.nome} ({o.estado})\n{resumir_extrativo(o.resultado, 3000)}" for o in t.papeis
                       if o.id != "integracao" and o.resultado]
            if resumos:
                linhas += ["", "Resultados dos outros papéis:", *resumos]
        return "\n".join(linhas)

    def _executar_papel(self, t: Tarefa, p: Papel, contexto: str) -> None:
        if t.cancelar.is_set():
            p.estado = "cancelado"
            return
        timeout = float(self.cfg.get("lab_timeout_s", 900) or 900)
        adquiriu = self._fila.acquire(timeout=30)
        if not adquiriu:
            p.estado = "falhou"
            p.erro = "limite de agentes simultâneos atingido"
            t.evento("erro", p.erro, p.id)
            return
        try:
            p.estado = "planejando"
            p.inicio = time.time()
            p.tarefa = p.resumo
            t.evento("inicio", f"{p.nome} começou", p.id)
            with self._lock_sessao:     # pasta_ativa é do cliente, não da thread: sem trava, papéis paralelos se atropelam
                try:
                    self.cliente.pasta_ativa = p.pasta or t.pasta   # a v2 cria a sessão já no workspace escolhido
                except (AttributeError, TypeError):
                    pass
                try:
                    sessao = self.cliente.criar_sessao(f"LunderCode · {p.nome} · {t.objetivo[:60]}", pasta=p.pasta or t.pasta)
                except TypeError:
                    sessao = self.cliente.criar_sessao(f"LunderCode · {p.nome} · {t.objetivo[:60]}")
            p.sessao = str(sessao.get("id"))
            with t._trava:
                t.sessoes[p.sessao] = p.id
            p.estado = "executando"
            t.evento("sessao", f"sessão {p.sessao[:12]} criada", p.id, {"sessao": p.sessao})
            modelo_papel = ciclo.escolher_modelo(self, t, p, t.tentativa_atual if p.id.startswith("correcao") else 0)
            prompt = self._prompt(t, p, contexto)
            p.modelo = p.modelo or (modelo_papel if modelo_papel != str(self.cfg.get("programador_modelo", "") or "") else "")
            self.traces.registrar(t.id, "prompt", papel=p.id, modelo=modelo_papel, texto=prompt)
            marca = time.time()
            enviar_kwargs = {}
            if self.auto_permissao:
                enviar_kwargs["on_approval"] = lambda pedido: self.cliente.responder_permissao(p.sessao, pedido["id"], "once")
            r = self.cliente.enviar(
                p.sessao, prompt,
                agente=str(self.cfg.get("core_agente", "") or ""),
                modelo=modelo_papel,
                esperar=True, timeout=timeout, **enviar_kwargs,
            )
            ciclo.registrar_chamada(self, t, p, r, modelo_papel, time.time() - marca)
            self.traces.registrar(t.id, "resposta", papel=p.id, texto=str(r.get("resposta") or ""))
            p.estado = "revisando"
            p.resultado = str(r.get("resposta") or "").strip()
            p.ferramentas = list(r.get("ferramentas") or [])
            p.arquivos = list(dict.fromkeys([*p.arquivos, *(r.get("arquivos") or [])]))
            if t.cancelar.is_set():
                p.estado = "cancelado"
                p.erro = "cancelado pelo usuário"
            elif not p.resultado:
                p.estado = "falhou"
                p.erro = "o agente terminou sem texto de resposta"
            else:
                p.estado = "concluido"
            t.evento("fim-papel", f"{p.nome}: {p.estado}", p.id)
        except ErroOpenCode as e:
            if t.cancelar.is_set():
                p.estado = "cancelado"
                p.erro = "cancelado pelo usuário"
            else:
                p.estado = "falhou"
                p.erro = seguranca.redigir(str(e), seguranca.segredos_config(self.cfg))[:1000]
            t.evento("erro", p.erro, p.id)
            if p.sessao:
                self.cliente.abortar(p.sessao)
        finally:
            p.fim = time.time()
            self._fila.release()

    # ---------- controle ----------

    def parar(self, id_: str) -> bool:
        with self._trava:
            t = self.tarefas.get(id_)
        if not t:
            return False
        if t.estado in ("concluido", "falhou", "cancelado"):
            return False
        t.cancelar.set()
        t.estado = "cancelado"
        for p in t.papeis:
            if p.sessao:
                self.cliente.abortar(p.sessao)
            if p.estado in ("aguardando", "planejando", "executando", "revisando"):
                p.estado = "cancelado"
                p.erro = "cancelado pelo usuário"
        t.evento("cancelado", "tarefa cancelada pelo usuário")
        self._log("lab:cancelar", t.id)
        return True

    def responder_permissao(self, id_: str, permissao: str, resposta: str) -> dict:
        with self._trava:
            t = self.tarefas.get(id_)
        if not t:
            return {"ok": False, "erro": "tarefa não existe"}
        item = t.permissoes.get(permissao)
        if not item:
            return {"ok": False, "erro": "permissão não existe ou já foi respondida"}
        try:
            self.cliente.responder_permissao(item["sessao"], permissao, resposta)
        except ErroOpenCode as e:
            return {"ok": False, "erro": str(e)}
        with t._trava:
            t.permissoes.pop(permissao, None)
        decisao = "permitido" if str(resposta).lower() not in ("nao", "não", "reject") else "negado"
        item = dict(item, resposta=decisao, respondida=time.time())
        t.evento("permissao", f"{decisao}: {item['titulo'][:160]}", item["papel"], {"resposta": decisao})
        self._log("lab:decisao", f"{t.id} {item['papel']} {decisao} {item['titulo'][:80]}")
        return {"ok": True, "decisao": decisao}

    def obter(self, id_: str) -> dict | None:
        with self._trava:
            t = self.tarefas.get(id_)
        return t.resumo_json() if t else None

    def listar(self) -> list[dict]:
        with self._trava:
            tarefas = list(self.tarefas.values())
        return [t.resumo_json() for t in sorted(tarefas, key=lambda x: x.criada, reverse=True)[:40]]

    def eventos(self, id_: str, desde: int = 0) -> list[dict]:
        with self._trava:
            t = self.tarefas.get(id_)
        return t.eventos_desde(desde) if t else []
