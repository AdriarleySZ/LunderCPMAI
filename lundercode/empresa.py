"""Modo Empresa: uma empresa virtual de desenvolvimento sobre o Esquadrão e o Orquestrador.

Hierarquia real, não decorativa:

- o **CEO** (modelo escolhido pelo RH) interpreta o objetivo, define o resultado esperado e
  aprova ou rejeita a entrega final com base nas evidências;
- o **Gerente de Operações** decompõe o objetivo em tarefas com critérios de aceitação e as
  distribui para os papéis reais do orquestrador (implementação, interface, segurança, testes…);
- os **funcionários** executam de verdade, em sessões nativas do LunderCode Core, com o modelo escolhido pelo RH;
- o **Gerente de Qualidade** reprova ou aprova cada tarefa usando a verificação real do
  Laboratório (testes executados de verdade) mais uma revisão independente com outro modelo.

Cada tarefa tem uma máquina de estados explícita, limite de correções e histórico; o projeto
inteiro é persistido em JSON na pasta de dados. Se o LunderCode Core estiver fora do ar, o projeto
recusa iniciar — a empresa nunca simula trabalho.
"""

import json
import threading
import time
import uuid
from collections import deque
from pathlib import Path

from . import roteador as roteador_mod, seguranca
from .config import pasta_dados
from .core.compat import ErroOpenCode, pasta_de_trabalho
from .rh import CARGOS, CARGO_PAPEL, FALHAS_DE_INFRAESTRUTURA, RH, _extrair_json

ESTADOS_TAREFA = ("pendente", "planejada", "aguardando_execucao", "em_execucao",
                  "aguardando_revisao", "reprovada", "em_correcao", "aprovada",
                  "concluida", "bloqueada", "cancelada", "falha")

TRANSICOES = {
    "pendente": {"planejada", "cancelada"},
    "planejada": {"aguardando_execucao", "cancelada"},
    "aguardando_execucao": {"em_execucao", "bloqueada", "cancelada"},
    "em_execucao": {"aguardando_revisao", "aguardando_execucao", "falha", "cancelada"},
    "aguardando_revisao": {"aprovada", "reprovada", "cancelada"},
    "reprovada": {"em_correcao", "bloqueada", "cancelada"},
    "em_correcao": {"aguardando_revisao", "falha", "bloqueada", "cancelada"},
    "aprovada": {"concluida"},
    "concluida": set(),
    "bloqueada": {"aguardando_execucao", "cancelada"},
    "cancelada": set(),
    "falha": {"aguardando_execucao", "bloqueada", "cancelada"},
}

ESTADOS_PROJETO = ("planejando", "executando", "aguardando_aprovacao", "aprovado",
                   "rejeitado", "concluido", "bloqueado", "cancelado", "falhou", "interrompido")
ESTADOS_PROJETO_ATIVOS = ("planejando", "executando", "aguardando_aprovacao")

_FUNCIONARIOS = [c for c, v in CARGOS.items() if not v["executivo"]]

PROMPT_CEO = """Você é o CEO de uma empresa de desenvolvimento de software. Analise o objetivo do
usuário e defina o resultado esperado. Responda SOMENTE com um JSON neste formato:
{"resultado_esperado": "...", "criterios_sucesso": ["...", "..."]}
Regras: critérios verificáveis e objetivos; português do Brasil; não escreva nem altere arquivos;
não invente fatos sobre o projeto. Objetivo do usuário:
%s"""

PROMPT_OPERACOES = """Você é o GERENTE DE OPERAÇÕES. Transforme o objetivo em um plano de tarefas.
Responda SOMENTE com um JSON neste formato:
{"tarefas": [{"titulo": "...", "descricao": "...", "cargo": "programador",
"criterios_aceitacao": ["..."]}]}
Regras:
- no máximo %d tarefas, na ordem em que devem ser executadas;
- cargo deve ser um destes: %s;
- cada tarefa precisa de critérios de aceitação verificáveis;
- tarefas pequenas, que um único funcionário consegue concluir;
- não escreva nem altere arquivos; responda em português do Brasil.

Objetivo: %s
Resultado esperado pelo CEO: %s
Critérios de sucesso: %s"""

PROMPT_QUALIDADE = """Você é o GERENTE DE QUALIDADE, independente de quem implementou. Avalie a
entrega de uma tarefa. Responda SOMENTE com um JSON neste formato:
{"aprovado": true, "problemas": [], "justificativa": "..."}
Se reprovar, liste em "problemas" objetos {"descricao", "gravidade", "evidencia", "correcao"}
com correções concretas. Regras: julgue pelos critérios de aceitação e pelas evidências; uma
afirmação de que "está correto" não substitui testes; não escreva nem altere arquivos; português
do Brasil.

Tarefa: %s
Critérios de aceitação: %s
Resumo do responsável pela execução: %s
Arquivos alterados: %s
Resultado da verificação automatizada: %s"""

PROMPT_CEO_FINAL = """Você é o CEO. Decida a entrega final do projeto com base nas evidências.
Responda SOMENTE com um JSON: {"decisao": "aprovar", "justificativa": "..."}
(decisao deve ser "aprovar" ou "rejeitar"; se rejeitar, dê instruções concretas na justificativa).
Regras: baseie-se nos resultados e nas revisões de qualidade abaixo; não aceite afirmações sem
evidência; não escreva nem altere arquivos; português do Brasil.

Objetivo: %s
Critérios de sucesso: %s
Resumo das tarefas: %s"""

PROMPT_CEO_REVISAO = """Você é o CEO. Antes da entrega, revise o resultado do projeto e decida se ele já
está pronto ou se ainda precisa de melhorias concretas.
Responda SOMENTE com um JSON: {"aprovado": true, "melhorias": [], "justificativa": "..."}
Regras: só peça melhoria com ganho real (correção, robustez, clareza, teste faltando); no máximo 3;
cada melhoria precisa ser executável sem mais contexto, no formato
{"titulo": "...", "descricao": "...", "criterios_aceitacao": ["..."]}; não repita o que já foi feito;
não invente arquivos; português do Brasil. Você mesmo vai executar as melhorias que pedir.
Objetivo: %s
Critérios de sucesso: %s
Resumo das tarefas: %s
Arquivos alterados: %s
Verificação automatizada: %s"""


def _cfg_int(cfg, chave: str, padrao: int, minimo: int = 0, maximo: int | None = None) -> int:
    """Lê um inteiro da configuração respeitando 0 (o `or padrao` antigo transformava 0 no padrão)."""
    try:
        valor = int(cfg.get(chave, padrao))
    except (TypeError, ValueError):
        valor = padrao
    valor = max(minimo, valor)
    return min(valor, maximo) if maximo is not None else valor


def _cfg_bool(cfg, chave: str, padrao: bool) -> bool:
    """Lê um booleano da configuração aceitando também "0"/"nao"/"false" vindos do formulário."""
    valor = cfg.get(chave, padrao)
    if isinstance(valor, str):
        return valor.strip().lower() not in ("", "0", "nao", "não", "false", "off", "desligado")
    return bool(valor)


def _tarefa_json(t: dict) -> dict:
    return {k: t.get(k) for k in (
        "id", "titulo", "descricao", "cargo", "papel", "modelo", "motivo_modelo", "categoria",
        "origem", "criterios_aceitacao", "estado", "tentativas", "correcoes", "resultado",
        "problemas", "erro", "inicio", "fim", "historico", "arquivos")}


class Empresa:
    def __init__(self, cfg, orquestrador, laboratorio, rh: RH, registro=None, memoria=None):
        self.cfg = cfg
        self.orquestrador = orquestrador
        self.lab = laboratorio
        self.rh = rh
        # Mesmo roteador do Laboratório: barato para o simples, forte para o difícil, subindo de
        # camada a cada falha. Sem camadas configuradas, quem decide é o RH (comportamento antigo).
        self.roteador = roteador_mod.Roteador(cfg, getattr(orquestrador, "metricas", None))
        self.registro = registro
        # Reutiliza o Brain existente; não cria um segundo sistema de memória/aprendizado.
        self.memoria = memoria
        self.projeto: dict | None = None
        self.historico: list[dict] = []
        self.eventos: deque = deque(maxlen=600)
        self._seq = 0
        self._trava = threading.Lock()
        self._parar = threading.Event()
        self._thread: threading.Thread | None = None
        self._iniciando = False   # reserva atômica do "slot" enquanto iniciar() valida e consulta o LunderCode Core
        self._gravacao_falhou = False   # evita um aviso por tentativa enquanto o disco continua com problema
        self.arquivo = pasta_dados() / "empresa.json"
        self._carregar()

    # ---------- infraestrutura ----------

    def _segredos(self) -> list[str]:
        return [str(self.cfg.get("router9_chave", "") or ""), str(self.cfg.get("opencode_senha", "") or "")]

    def _redigir(self, texto, limite: int = 600) -> str:
        """Todo texto de erro que vai para o projeto, para o disco ou para a interface passa por aqui."""
        return seguranca.redigir(str(texto), self._segredos())[:limite]

    def evento(self, tipo: str, texto: str, tarefa: str = "", dados: dict | None = None) -> None:
        with self._trava:
            self._seq += 1
            ev = {"seq": self._seq, "t": time.time(), "tipo": tipo,
                  "texto": seguranca.redigir(str(texto), self._segredos())[:2000], "tarefa": tarefa}
            if dados:
                ev["dados"] = dados
            self.eventos.append(ev)
        if self.registro:
            try:
                self.registro.registrar("empresa:" + tipo, str(texto)[:400])
            except Exception:
                pass

    def mensagem(self, de: str, para: str, texto: str, tarefa: str = "") -> None:
        """Conversa REAL entre cargos: o texto é conteúdo produzido no fluxo (briefing, entrega, parecer,
        decisão), não uma frase de enfeite. A interface usa estes eventos para os balões do escritório."""
        texto = " ".join(str(texto or "").split())
        if texto:
            self.evento("mensagem", texto[:600], tarefa, {"de": de, "para": para})

    def eventos_desde(self, desde: int = 0) -> list[dict]:
        return [e for e in list(self.eventos) if e["seq"] > int(desde)]

    def _carregar(self) -> None:
        try:
            dados = json.loads(self.arquivo.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if not isinstance(dados, dict):
            return
        self.historico = [p for p in dados.get("historico", []) if isinstance(p, dict)][:6]
        atual = dados.get("atual")
        if isinstance(atual, dict) and atual.get("estado") in ESTADOS_PROJETO_ATIVOS:
            self._recuperar_interrompido(atual)

    def _recuperar_interrompido(self, p: dict) -> None:
        """O app fechou com um projeto em andamento: ele não pode simplesmente sumir.

        Marca como "interrompido", fecha as tarefas abertas e guarda no histórico. Nada é retomado sozinho.
        """
        agora = time.time()
        p["estado"] = "interrompido"
        p["fim"] = agora
        p["erro"] = "o aplicativo foi fechado com este projeto em andamento; nada foi retomado sozinho"
        p.pop("tarefa_lab_ativa", None)
        for t in p.get("tarefas") or []:
            if isinstance(t, dict) and t.get("estado") not in ("concluida", "aprovada", "cancelada", "falha"):
                antigo = t.get("estado", "?")
                t["estado"] = "cancelada"
                t.setdefault("historico", []).append({"t": agora, "de": antigo, "para": "cancelada",
                                                      "motivo": "aplicativo fechado durante a execução"})
        if p.get("id") and all(h.get("id") != p.get("id") for h in self.historico):
            try:
                self.historico.insert(0, self._resumo_projeto(p))
                del self.historico[6:]
            except (KeyError, TypeError):
                pass
        self.evento("aviso", f"projeto {p.get('id', '?')} estava em andamento quando o aplicativo fechou; "
                             "marcado como interrompido")
        self._salvar()

    def _salvar(self) -> bool:
        """Grava empresa.json. Falha de gravação vira evento de aviso (uma vez por sequência de falhas)."""
        try:
            self.arquivo.parent.mkdir(parents=True, exist_ok=True)
            dados = {"historico": self.historico[:6], "atual": self.projeto}
            tmp = self.arquivo.with_suffix(".tmp")
            tmp.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(self.arquivo)
        except OSError as e:
            if not self._gravacao_falhou:
                self._gravacao_falhou = True
                self.evento("aviso", f"não consegui salvar o estado da empresa em disco ({type(e).__name__}); "
                                     "o projeto continua em memória, mas pode se perder se o aplicativo fechar")
            return False
        if self._gravacao_falhou:
            self._gravacao_falhou = False
            self.evento("aviso", "a gravação do estado da empresa voltou a funcionar")
        return True

    def tarefa_atual_do_cargo(self, cargo: str) -> dict | None:
        """A tarefa não concluída/cancelada mais relevante deste cargo no projeto em andamento, se houver."""
        with self._trava:
            p = self.projeto
            if not p:
                return None
            tarefas = [dict(t) for t in (p.get("tarefas") or []) if t.get("cargo") == cargo]
        ativas = {"em_execucao", "em_correcao", "aguardando_revisao", "reprovada"}
        for t in tarefas:
            if t.get("estado") in ativas:
                return t
        for t in tarefas:
            if t.get("estado") not in ("concluida", "cancelada"):
                return t
        return None

    # ---------- máquina de estados ----------

    def transicionar(self, tarefa: dict, novo: str, motivo: str = "") -> None:
        atual = tarefa["estado"]
        if novo not in ESTADOS_TAREFA:
            raise ValueError(f"estado de tarefa desconhecido: {novo}")
        if novo not in TRANSICOES.get(atual, set()):
            raise ValueError(f"transição inválida: {atual} → {novo}")
        tarefa["estado"] = novo
        tarefa["historico"].append({"t": time.time(), "de": atual, "para": novo,
                                    "motivo": motivo[:400]})
        self.evento("tarefa", f"{tarefa['titulo'][:60]}: {atual} → {novo}"
                    + (f" ({motivo[:120]})" if motivo else ""), tarefa["id"])

    # ---------- chamadas aos executivos (LLM real via LunderCode Core) ----------

    def _escolher_executivo(self, cargo: str, excluir=()) -> dict:
        """Modelo do cargo executivo.

        O CEO pode ser fixado num modelo específico nos Ajustes (`empresa_ceo_modelo`) — por
        exemplo, o DeepSeek do combo do 9Router. Se esse modelo falhar, a substituição normal
        assume (o projeto não morre por causa de um provedor fora do ar).
        """
        excluir = set(excluir or ())
        if cargo == "ceo":
            fixo = str(self.cfg.get("empresa_ceo_modelo", "") or "").strip()
            if fixo and fixo not in excluir:
                entrada = self.rh.obter(fixo)
                conectado = bool(entrada and entrada.get("conectado"))
                return {"modelo": fixo,
                        "motivo": ("CEO fixado nos Ajustes" if conectado else
                                   "CEO fixado nos Ajustes (não consta como conectado agora)"),
                        "fonte": "configurado", "fixado": False, "indisponivel": not conectado}
        return self.rh.escolher(cargo, excluir=excluir)

    def _chamar_executivo(self, cargo: str, prompt: str, timeout: float,
                          excluir=()) -> dict:
        """Chama o modelo do cargo numa sessão própria, permitindo excluir falhas anteriores."""
        escolha = self._escolher_executivo(cargo, excluir=excluir)
        modelo = escolha.get("modelo") or str(self.cfg.get("programador_modelo", "") or "")
        if not modelo:
            raise ErroOpenCode("nenhum modelo disponível para o cargo " + cargo)
        if modelo in set(excluir or ()):
            raise ErroOpenCode("nenhum modelo alternativo disponível para o cargo " + cargo)
        cliente = self.orquestrador.cliente
        inicio = time.time()
        esp = CARGOS[cargo]["especialidades"][0]
        try:
            sessao = cliente.criar_sessao(f"Empresa · {CARGOS[cargo]['nome']} · {prompt[:40]}")
            r = cliente.enviar(str(sessao.get("id")), prompt, modelo=modelo, esperar=True,
                               timeout=timeout)
        except Exception as e:
            latencia = round(time.time() - inicio, 2)
            # Erro de transporte/API: só conta contra o modelo se não for falha de infraestrutura.
            self.rh.registrar_falha(modelo, esp, self._redigir(e, 500), latencia)
            if isinstance(e, ErroOpenCode):
                raise
            raise ErroOpenCode(self._redigir(e, 500)) from e
        texto = str(r.get("resposta") or "").strip()
        latencia = round(time.time() - inicio, 2)
        if not texto:
            self.rh.registrar_resultado(modelo, esp, False, latencia)
            raise ErroOpenCode(f"o modelo {modelo} respondeu vazio")
        dados = _extrair_json(texto)
        # Resposta em texto não é sucesso se o cargo exige JSON estruturado.
        self.rh.registrar_resultado(modelo, esp, dados is not None, latencia)
        return {"modelo": modelo, "motivo": escolha.get("motivo", ""), "texto": texto,
                "json": dados, "latencia_s": latencia,
                "fixado": bool(escolha.get("fixado") or self.rh.modo() == "manual")}

    def _chamar_executivo_com_json(self, cargo: str, prompt: str, timeout: float,
                                   tentativas: int = 3) -> dict:
        """Exige JSON válido e troca de modelo após falha, sem violar fixações manuais."""
        ultimo: Exception | None = None
        excluidos: list[str] = []
        modelo_fixo = False
        for indice in range(max(1, min(int(tentativas or 1), 4))):
            try:
                sufixo = ""
                if indice:
                    sufixo = ("\n\nSua resposta anterior falhou na validação. Responda novamente SOMENTE "
                              "com um objeto JSON válido, sem markdown nem texto adicional. Preserve o conteúdo pedido.")
                r = self._chamar_executivo(cargo, prompt + sufixo,
                                           timeout, excluir=excluidos)
            except ErroOpenCode as e:
                ultimo = e
                # Falha de transporte/autenticação pode ser global; ainda tentamos um alternativo,
                # exceto quando o usuário fixou o modelo ou está no modo manual.
                if modelo_fixo or self.rh.modo() == "manual":
                    break
                escolha = self._escolher_executivo(cargo, excluir=excluidos)
                if escolha.get("fixado") or self.rh.modo() == "manual":
                    modelo_fixo = True
                    break
                modelo = escolha.get("modelo", "")
                if modelo and modelo not in excluidos:
                    excluidos.append(modelo)
                    continue
                break
            modelo_fixo = bool(r.get("fixado"))
            if r.get("json"):
                return r
            ultimo = ErroOpenCode(f"o modelo {r['modelo']} não respondeu em JSON válido")
            self.evento("aviso", f"{cargo}: resposta fora do formato esperado; avaliando alternativa")
            if modelo_fixo or self.rh.modo() == "manual":
                # Repetir com instrução corretiva é permitido, mas nunca trocar um modelo fixado.
                if indice + 1 < max(1, min(int(tentativas or 1), 4)):
                    continue
                break
            if r["modelo"] and r["modelo"] not in excluidos:
                excluidos.append(r["modelo"])
        raise ErroOpenCode(str(ultimo or "falha desconhecida"))

    def _memoria_compativel(self, pasta: str | Path) -> bool:
        if not self.memoria:
            return False
        try:
            projeto_memoria = self.memoria.projeto()
            if projeto_memoria.get("pessoal"):
                return False
            a = Path(projeto_memoria["caminho"]).resolve()
            b = Path(pasta).resolve()
            return a == b
        except Exception:
            return False

    def _registrar_aprendizado(self, p: dict, t: dict, confirmado: bool) -> None:
        """Guarda lições de erros no Brain existente; só marca como fato quando a correção passou."""
        if not self._memoria_compativel(p.get("pasta", "")) or not t.get("problemas"):
            return
        try:
            problemas = []
            for item in t.get("problemas", [])[:6]:
                if not isinstance(item, dict):
                    continue
                problemas.append({
                    "problema": str(item.get("descricao") or "problema não especificado")[:250],
                    "evidencia": str(item.get("evidencia") or "não informada")[:250],
                    "correcao": str(item.get("correcao") or "revisar manualmente")[:250],
                })
            if not problemas:
                return
            status = "CORREÇÃO VALIDADA" if confirmado else "NÃO RESOLVIDO — requer revisão humana"
            titulo = ("Modo Empresa — aprendizado: " + str(t.get("titulo") or "tarefa"))[:150]
            conteudo = (f"Resultado: {status}. Projeto: {p.get('objetivo','')[:300]}. "
                        f"Tarefa: {t.get('titulo','')[:250]}. Problemas e correções: "
                        + json.dumps(problemas, ensure_ascii=False)
                        + (". A tarefa foi aprovada após a correção; use como referência, não como regra universal."
                           if confirmado else ". A tarefa não foi validada; não tratar esta correção como solução comprovada."))[:4000]
            tipo = "fato" if confirmado else "inferencia"
            fonte = f"Modo Empresa · tarefa {t.get('id','?')} · {'revisão aprovada' if confirmado else 'bloqueio sem validação'}"
            existentes = self.memoria.listar(q=titulo, categoria="erros", limite=20).get("itens", [])
            prefixo_fonte = "Modo Empresa · tarefa " + str(t.get("id", "?"))
            atual = next((m for m in existentes if m.get("titulo") == titulo and m.get("fonte", "").startswith(prefixo_fonte)), None)
            if atual:
                self.memoria.atualizar(atual["id"], {"categoria": "erros", "titulo": titulo,
                    "conteudo": conteudo, "tipo": tipo, "fonte": fonte,
                    "tags": ["empresa", "aprendizado", "qualidade", "correcao"]})
            else:
                self.memoria.criar({"categoria": "erros", "titulo": titulo, "conteudo": conteudo,
                    "tipo": tipo, "fonte": fonte,
                    "tags": ["empresa", "aprendizado", "qualidade", "correcao"]})
            self.evento("aprendizado", f"lição {'validada' if confirmado else 'não validada'} registrada no Brain", t.get("id", ""))
        except Exception as e:
            self.evento("aviso", f"não foi possível salvar aprendizado no Brain: {self._redigir(e, 300)}", t.get("id", ""))

    def _contexto_aprendizado(self, p: dict, t: dict) -> str:
        """Recupera só lições relevantes do Brain do mesmo workspace."""
        if not self._memoria_compativel(p.get("pasta", "")):
            return ""
        try:
            consulta = "erros aprendizados correção qualidade testes " + t.get("titulo", "") + " " + t.get("descricao", "")
            ctx = self.memoria.contexto(consulta, limite=4).get("texto", "")
            return ctx[:2500]
        except Exception:
            return ""

    # ---------- ciclo de vida ----------

    def iniciar(self, objetivo: str, pasta: Path | None = None) -> dict:
        if not bool(self.cfg.get("empresa_ativa", True)):
            raise ValueError("o Modo Empresa está desativado nos Ajustes")
        # Reserva atômica: checar e ocupar o "slot" na mesma seção crítica. Antes a checagem e a
        # gravação do projeto ficavam em locks separados, com uma chamada de rede no meio, e duas
        # requisições simultâneas conseguiam iniciar dois projetos.
        with self._trava:
            if self._iniciando or (self.projeto and self.projeto["estado"] in ESTADOS_PROJETO_ATIVOS):
                raise ValueError("já existe um projeto em andamento; espere terminar ou pare o atual")
            if self._thread is not None and self._thread.is_alive():
                raise ValueError("o projeto anterior ainda está encerrando; tente de novo em instantes")
            self._iniciando = True
        try:
            objetivo = str(objetivo or "").strip()
            if len(objetivo) < 8:
                raise ValueError("descreva o objetivo com pelo menos 8 caracteres")
            if len(objetivo) > 8000:
                raise ValueError("objetivo grande demais (máximo 8000 caracteres)")
            saude = self.orquestrador.cliente.saude()
            if not saude.get("ok"):
                raise ErroOpenCode(saude.get("erro") or "9Router indisponível: a empresa não simula trabalho")
            pasta = Path(pasta).resolve() if pasta else pasta_de_trabalho(self.cfg)
            if not pasta.is_dir():
                raise ValueError("a pasta do workspace não existe")

            self._parar.clear()
            projeto = {
                "id": uuid.uuid4().hex[:10], "objetivo": objetivo, "pasta": str(pasta),
                "estado": "planejando", "criado": time.time(), "inicio": 0.0, "fim": 0.0,
                "resultado_esperado": "", "criterios_sucesso": [],
                "executivos": {}, "tarefas": [], "decisao_final": None, "erro": "",
            }
            with self._trava:
                self.projeto = projeto
        finally:
            with self._trava:
                self._iniciando = False
        self.evento("projeto", f"projeto {projeto['id']} criado: {objetivo[:120]}")
        self.orquestrador.garantir_escuta()
        self._thread = threading.Thread(target=self._rodar, args=(projeto,), daemon=True,
                                        name=f"empresa-{projeto['id']}")
        self._thread.start()
        return self.resumo()

    def _definir_estado(self, p: dict, novo: str) -> bool:
        """Muda o estado do projeto pela thread de trabalho sem pisar num cancelamento.

        Devolve False (e não altera nada) se o projeto já foi cancelado: o estado "cancelado" é final.
        Não emite eventos aqui dentro: `evento()` usa o mesmo lock.
        """
        with self._trava:
            if self._parar.is_set() or p["estado"] == "cancelado":
                return False
            p["estado"] = novo
            return True

    def _cancelado(self, p: dict) -> bool:
        return self._parar.is_set() or p["estado"] == "cancelado"

    def parar(self) -> bool:
        with self._trava:
            p = self.projeto
            if not p or p["estado"] not in ESTADOS_PROJETO_ATIVOS:
                return False
            # Sinal e estado mudam juntos, sob o lock, para a thread de trabalho nunca ver um sem o outro.
            self._parar.set()
            p["estado"] = "cancelado"
            p["fim"] = time.time()
        for t in p["tarefas"]:
            if t["estado"] not in ("concluida", "aprovada", "cancelada", "falha"):
                try:
                    self.transicionar(t, "cancelada", "projeto cancelado pelo usuário")
                except ValueError:
                    t["estado"] = "cancelada"
        tid = p.get("tarefa_lab_ativa")
        if tid:
            try:
                self.orquestrador.parar(tid)
            except Exception:
                pass
        self.evento("projeto", "projeto cancelado pelo usuário")
        self._salvar()
        return True

    def decidir(self, aprovado: bool, justificativa: str = "") -> dict:
        """Intervenção humana na entrega final (quando a aprovação humana está ligada)."""
        with self._trava:
            p = self.projeto
        if not p or p["estado"] != "aguardando_aprovacao":
            return {"ok": False, "erro": "não há entrega aguardando a sua decisão"}
        p["decisao_final"] = {"origem": "usuario", "aprovado": bool(aprovado),
                              "justificativa": str(justificativa)[:2000], "quando": time.time()}
        p["estado"] = "concluido" if aprovado else "rejeitado"
        p["fim"] = time.time()
        self.evento("decisao", f"usuário {'aprovou' if aprovado else 'rejeitou'} a entrega")
        self.historico.insert(0, self._resumo_projeto(p))
        del self.historico[6:]
        self._salvar()
        return {"ok": True, "estado": p["estado"]}

    # ---------- fluxo principal ----------

    def _rodar(self, p: dict) -> None:
        try:
            p["inicio"] = time.time()
            self.rh.descobrir()
            p["executivos"] = {c: self._escolher_executivo(c) for c in ("ceo", "operacoes", "qualidade")}
            for cargo, esc in p["executivos"].items():
                self.evento("selecao", f"{CARGOS[cargo]['nome']}: {esc.get('modelo') or '—'} — "
                                       f"{esc.get('motivo', '')}")
            timeout = max(120.0, float(self.cfg.get("lab_timeout_s", 900) or 900))

            # 1) CEO define o resultado esperado.
            r = self._chamar_executivo_com_json(
                "ceo", PROMPT_CEO % p["objetivo"], timeout)
            p["resultado_esperado"] = str(r["json"].get("resultado_esperado") or "")[:2000]
            criterios = r["json"].get("criterios_sucesso")
            p["criterios_sucesso"] = [str(c)[:300] for c in criterios if str(c).strip()][:8] \
                if isinstance(criterios, list) else []
            self.evento("ceo", f"CEO ({r['modelo']}) definiu o resultado esperado")
            self.mensagem("ceo", "operacoes", "Resultado esperado: " + p["resultado_esperado"]
                          + (" Critérios: " + "; ".join(p["criterios_sucesso"]) if p["criterios_sucesso"] else ""))

            # 2) Operações decompõe em tarefas reais.
            max_tarefas = _cfg_int(self.cfg, "empresa_max_tarefas", 6, minimo=1, maximo=8)
            r = self._chamar_executivo_com_json(
                "operacoes",
                PROMPT_OPERACOES % (max_tarefas, ", ".join(_FUNCIONARIOS), p["objetivo"],
                                    p["resultado_esperado"], "; ".join(p["criterios_sucesso"])),
                timeout)
            tarefas_brutas = r["json"].get("tarefas")
            if not isinstance(tarefas_brutas, list) or not tarefas_brutas:
                raise ErroOpenCode("o gerente de operações não devolveu tarefas válidas")
            p["tarefas"] = self._montar_tarefas(tarefas_brutas[:max_tarefas])
            self.evento("operacoes", f"Operações ({r['modelo']}) criou {len(p['tarefas'])} tarefa(s)")
            self.mensagem("operacoes", "ceo", f"Plano com {len(p['tarefas'])} tarefa(s): "
                          + "; ".join(f"{t['titulo'][:60]} ({CARGOS[t['cargo']]['nome']})" for t in p["tarefas"]))
            self._salvar()

            # 3) Checkpoint de segurança antes de qualquer alteração no workspace.
            try:
                self.lab.criar_checkpoint(f"empresa {p['id']}: antes de iniciar")
            except Exception as e:
                self.evento("aviso", f"não consegui criar o checkpoint inicial: {self._redigir(e, 300)}")

            # 4) Execução sequencial: evita dois agentes nos mesmos arquivos ao mesmo tempo.
            if not self._definir_estado(p, "executando"):
                return
            for t in p["tarefas"]:
                if self._parar.is_set():
                    return
                self.transicionar(t, "planejada")
                self.transicionar(t, "aguardando_execucao")
                self._executar_e_revisar(p, t, timeout)
                if t["estado"] in ("bloqueada", "falha"):
                    if not self._definir_estado(p, "bloqueado"):
                        return
                    p["erro"] = (f"a tarefa '{t['titulo'][:80]}' ficou {t['estado']}: "
                                 f"{t.get('erro') or 'sem detalhe'}")[:600]
                    self.evento("bloqueio", p["erro"])
                    self.historico.insert(0, self._resumo_projeto(p))
                    del self.historico[6:]
                    self._salvar()
                    return

            # 5) Revisão do CEO: ele mesmo melhora o que faltar antes de entregar.
            if _cfg_bool(self.cfg, "empresa_ceo_revisao", True):
                self._revisao_do_ceo(p, timeout)

            # 6) Decisão final.
            if self._parar.is_set():
                return
            self._decisao_final(p, timeout)
        except ErroOpenCode as e:
            if self._cancelado(p):
                self.evento("aviso", "erro ignorado: o projeto já tinha sido cancelado")
            else:
                p["erro"] = self._redigir(e, 1000)
                self._definir_estado(p, "falhou")
                self.evento("erro", p["erro"])
        except Exception as e:  # noqa: BLE001 — nunca deixar o projeto preso em "executando"
            if self._cancelado(p):
                # Ex.: a thread tentou transicionar uma tarefa que o cancelamento já marcou como cancelada.
                self.evento("aviso", "erro ignorado: o projeto já tinha sido cancelado")
            else:
                p["erro"] = self._redigir(f"erro interno na empresa: {e}", 1000)
                self._definir_estado(p, "falhou")
                self.evento("erro", p["erro"])
        finally:
            if p["estado"] in ("planejando", "executando"):
                self._definir_estado(p, "falhou")
            p["fim"] = p["fim"] or time.time()
            if p["estado"] not in ESTADOS_PROJETO_ATIVOS and \
                    (not self.historico or self.historico[0].get("id") != p["id"]):
                self.historico.insert(0, self._resumo_projeto(p))
                del self.historico[6:]
            self.evento("fim", f"projeto {p['estado']}")
            self._salvar()

    def _montar_tarefas(self, brutas: list, prefixo: str = "t") -> list[dict]:
        tarefas = []
        for i, bruta in enumerate(brutas, 1):
            if not isinstance(bruta, dict):
                continue
            titulo = str(bruta.get("titulo") or bruta.get("descricao") or f"Tarefa {i}")[:200]
            cargo = str(bruta.get("cargo") or "programador").strip().lower()
            if cargo not in CARGO_PAPEL:
                cargo = "programador"
            criterios = bruta.get("criterios_aceitacao")
            if not isinstance(criterios, list) or not criterios:
                criterios = ["a entrega cumpre a descrição da tarefa sem quebrar o que já existia"]
            descricao = str(bruta.get("descricao") or titulo)[:3000]
            categoria = roteador_mod.classificar(titulo + "\n" + descricao, CARGO_PAPEL[cargo])
            modelo_rota, motivo_rota = self.roteador.escolher(categoria)
            if modelo_rota:
                # Camadas configuradas nos Ajustes: simples no barato, difícil no forte.
                escolha = {"modelo": modelo_rota,
                           "motivo": f"roteamento ({categoria}): {motivo_rota}"}
            else:
                escolha = self.rh.escolher(cargo)
            tarefas.append({
                "id": f"{prefixo}{i}", "titulo": titulo, "descricao": descricao,
                "cargo": cargo, "papel": CARGO_PAPEL[cargo], "categoria": categoria,
                "origem": "plano",
                "modelo": escolha.get("modelo", ""), "motivo_modelo": escolha.get("motivo", ""),
                "criterios_aceitacao": [str(c)[:300] for c in criterios][:6],
                "estado": "pendente", "tentativas": 0, "correcoes": 0,
                "resultado": "", "problemas": [], "erro": "",
                "inicio": 0.0, "fim": 0.0, "historico": [],
            })
        if not tarefas:
            raise ErroOpenCode("o plano de operações não continha nenhuma tarefa aproveitável")
        return tarefas

    # ---------- execução + revisão ----------

    def _executar_e_revisar(self, p: dict, t: dict, timeout: float) -> None:
        max_correcoes = _cfg_int(self.cfg, "empresa_max_correcoes", 3, minimo=0, maximo=10)
        max_substituicoes = _cfg_int(self.cfg, "empresa_max_substituicoes", 2, minimo=0, maximo=10)
        substituicoes = 0
        instrucao_extra = ""
        while not self._parar.is_set():
            if t["estado"] in ("aguardando_execucao",):
                self.transicionar(t, "em_execucao")
            t["tentativas"] += 1
            t["inicio"] = t["inicio"] or time.time()
            ok = self._executar_no_lab(p, t, timeout, instrucao_extra)
            if self._parar.is_set():
                return
            if not ok:
                # Falha de execução (não de qualidade): alimentar as estatísticas reais do RH.
                classe = self.rh.registrar_falha(t.get("modelo", ""), CARGOS[t["cargo"]]["especialidades"][0],
                                                 t.get("erro", ""))
                self.evento("falha", f"{t['titulo'][:60]}: falha de {classe}"
                            + (" (infraestrutura: não penaliza o modelo)"
                               if classe in FALHAS_DE_INFRAESTRUTURA else ""), t["id"])
                self.mensagem(t["cargo"], "operacoes", f"Não consegui concluir ({classe}): {str(t.get('erro', ''))[:300]}", t["id"])
                fixado = t["modelo"] in self.rh.fixados().values()
                if classe in ("indisponivel", "autenticacao", "limite_uso", "conexao", "timeout") \
                        and not fixado and substituicoes < max_substituicoes:
                    tentados = [h.get("modelo") for h in t["historico"] if h.get("modelo")]
                    escolha: dict = {}
                    # 1º: sobe uma camada de roteamento (barato → médio → forte), se configuradas.
                    categoria = t.get("categoria") or roteador_mod.classificar(
                        t["titulo"] + "\n" + t.get("descricao", ""), t.get("papel", ""))
                    escalado, motivo_escalada = self.roteador.escolher(
                        categoria, tentativa=substituicoes + 1)
                    if escalado and escalado != t["modelo"] and escalado not in tentados:
                        escolha = {"modelo": escalado,
                                   "motivo": f"subiu de camada após falha de {classe}: {motivo_escalada}"}
                    else:   # 2º: o RH procura outro modelo conectado para o cargo
                        escolha = self.rh.escolher(t["cargo"], excluir=tentados + [t["modelo"]])
                    if escolha.get("modelo"):
                        substituicoes += 1
                        antigo = t["modelo"]
                        t["modelo"] = escolha["modelo"]
                        t["motivo_modelo"] = f"substituição após falha de {classe}: {escolha['motivo']}"
                        self.evento("substituicao",
                                    f"{t['titulo'][:50]}: {antigo or '—'} → {t['modelo']} "
                                    f"({classe})", t["id"])
                        self.transicionar(t, "aguardando_execucao",
                                          f"nova tentativa com {t['modelo']}")
                        continue
                if t["estado"] in ("em_execucao", "em_correcao"):
                    self.transicionar(t, "falha", t.get("erro", "")[:200])
                if t["tentativas"] < 2 and not fixado:
                    # uma segunda chance sem trocar de modelo
                    self.transicionar(t, "aguardando_execucao", "nova tentativa, mesmo modelo")
                    continue
                self.transicionar(t, "bloqueada", t.get("erro", "")[:200] or "falha persistente")
                return

            # Execução concluída → revisão independente de qualidade.
            if t["estado"] in ("em_execucao", "em_correcao"):
                self.transicionar(t, "aguardando_revisao")
            self.mensagem(t["cargo"], "qualidade", "Entrega pronta: " + (t.get("resultado") or "(sem resumo)")[:400], t["id"])
            veredito = self._revisar(p, t, timeout)
            if self._parar.is_set():
                return
            if veredito["aprovado"]:
                self.transicionar(t, "aprovada", veredito["justificativa"][:200])
                self.transicionar(t, "concluida")
                t["fim"] = time.time()
                self.rh.registrar_resultado(t["modelo"], CARGOS[t["cargo"]]["especialidades"][0],
                                            True, (t["fim"] - t["inicio"]) if t["inicio"] else 0)
                if t.get("correcoes", 0) > 0 and t.get("problemas"):
                    self._registrar_aprendizado(p, t, confirmado=True)
                self._salvar()
                return
            t["problemas"] = veredito["problemas"]
            self.transicionar(t, "reprovada", veredito["justificativa"][:200])
            if veredito.get("bloquear"):
                self.transicionar(t, "bloqueada", "verificação automatizada não executada; configure os testes no Laboratório")
                self._salvar()
                return
            if t["correcoes"] >= max_correcoes:
                self.transicionar(t, "bloqueada",
                                  f"limite de {max_correcoes} correções atingido")
                self.rh.registrar_resultado(t["modelo"],
                                            CARGOS[t["cargo"]]["especialidades"][0], False)
                self._registrar_aprendizado(p, t, confirmado=False)
                return
            t["correcoes"] += 1
            instrucao_extra = self._instrucao_correcao(veredito)
            self.transicionar(t, "em_correcao", f"correção {t['correcoes']}/{max_correcoes}")
            self._salvar()

    def _executar_no_lab(self, p: dict, t: dict, timeout: float, instrucao_extra: str) -> bool:
        """Delega a execução real ao orquestrador existente, com o modelo escolhido pelo RH."""
        objetivo = (f"[Empresa {p['id']} · {t['cargo']}] {t['titulo']}\n\n{t['descricao']}\n\n"
                    f"Critérios de aceitação:\n- " + "\n- ".join(t["criterios_aceitacao"]))
        if instrucao_extra:
            objetivo += "\n\nCorreções exigidas pela qualidade:\n" + instrucao_extra
        aprendizados = self._contexto_aprendizado(p, t)
        if aprendizados:
            objetivo += ("\n\nLições anteriores relevantes recuperadas do Brain do projeto "
                         "(considere-as criticamente; só aplique se forem pertinentes):\n" + aprendizados)
        try:
            r = self.orquestrador.iniciar(objetivo, papeis=[t["papel"]], modo="individual",
                                          pasta=Path(p["pasta"]),
                                          modelos={t["papel"]: t["modelo"]} if t["modelo"] else None)
        except (ValueError, ErroOpenCode) as e:
            t["erro"] = self._redigir(e)
            return False
        tid = r["id"]
        p["tarefa_lab_ativa"] = tid
        self.evento("execucao", f"{t['titulo'][:60]} → papel {t['papel']}"
                    + (f" com {t['modelo']}" if t["modelo"] else ""), t["id"])
        self.mensagem("operacoes", t["cargo"], (f"Correção pedida: {instrucao_extra[:300]}" if instrucao_extra
                      else f"{t['titulo']}. Critérios: " + "; ".join(t["criterios_aceitacao"])), t["id"])
        limite = time.time() + timeout * 2 + 60
        inicio, avisado, pediu = time.time(), time.time(), False
        while time.time() < limite and not self._parar.is_set():
            dados = self.orquestrador.obter(tid)
            if dados and any(not x.get("resposta") for x in dados.get("permissoes") or []) and not t.get("avisou_permissao"):
                t["avisou_permissao"] = True
                aviso = "Parado esperando sua permissão: aprove ou negue no Modo Empresa."
                self.evento("aviso", aviso, t["id"])
                self.mensagem(t["cargo"], "operacoes", aviso, t["id"])
            if not dados:
                t["erro"] = "a tarefa sumiu do orquestrador"
                return False
            if dados["estado"] in ("concluido", "falhou", "cancelado"):
                p["tarefa_lab_ativa"] = ""
                papel = (dados.get("papeis") or [{}])[0]
                t["resultado"] = str(papel.get("resultado") or "")[:4000]
                t["arquivos"] = papel.get("arquivos", [])
                if dados["estado"] == "concluido":
                    return True
                t["erro"] = self._redigir(papel.get("erro") or dados.get("erro")
                                          or f"o papel terminou como {dados['estado']}")
                return False
            if dados.get("permissoes") and not pediu:
                pediu = True
                self.evento("execucao", "Aguardando sua permissão: abra o Laboratório e aprove ou negue o pedido", t["id"])
            elif not dados.get("permissoes"):
                pediu = False
            if time.time() - avisado >= 60:
                avisado = time.time()
                self.evento("execucao", f"{t['papel']} ainda em andamento há {int((avisado - inicio) // 60)} min "
                                        f"(estado: {dados['estado']})", t["id"])
            time.sleep(1.0)
        if not self._parar.is_set():
            try:
                self.orquestrador.parar(tid)
            except Exception:
                pass
            t["erro"] = "tempo máximo esgotado esperando a execução"
        p["tarefa_lab_ativa"] = ""
        return False

    def _revisar(self, p: dict, t: dict, timeout: float) -> dict:
        """Qualidade: verificação automatizada real + revisão independente com outro modelo."""
        try:
            testes = self.lab.executar_testes("")
        except Exception as e:
            testes = {"ok": False, "executado": False, "erro": self._redigir(e)}
        resumo_testes = json.dumps({k: testes.get(k) for k in
                                    ("ok", "executado", "comando", "total", "falhas", "erro")},
                                   ensure_ascii=False)
        try:
            r = self._chamar_executivo_com_json(
                "qualidade",
                PROMPT_QUALIDADE % (t["titulo"] + "\n" + t["descricao"],
                                    "; ".join(t["criterios_aceitacao"]),
                                    (t.get("resultado") or "(sem resumo)")[:2500],
                                    ", ".join(t.get("arquivos") or [])[:1500] or "(não informado)",
                                    resumo_testes),
                timeout)
            dados = r["json"]
            aprovado = bool(dados.get("aprovado"))
            problemas = dados.get("problemas") if isinstance(dados.get("problemas"), list) else []
            justificativa = str(dados.get("justificativa") or "")[:1000]
            self.evento("qualidade", f"Qualidade ({r['modelo']}): "
                        f"{'aprovou' if aprovado else 'reprovou'} {t['titulo'][:50]}", t["id"])
        except ErroOpenCode as e:
            # Sem revisão de modelo, a verificação automatizada sozinha decide.
            aprovado = bool(testes.get("executado") and testes.get("ok"))
            problemas = [] if aprovado else [{"descricao": self._redigir(e, 300), "gravidade": "media",
                                              "evidencia": "revisão de qualidade indisponível",
                                              "correcao": "verifique o 9Router e tente de novo"}]
            justificativa = ("revisão por modelo indisponível; decisão pela verificação "
                             "automatizada: " + resumo_testes)[:1000]
            self.evento("aviso", f"qualidade sem modelo: {self._redigir(e, 300)}", t["id"])
        bloquear = False
        if testes.get("executado") and not testes.get("ok"):
            aprovado = False
            problemas = list(problemas) + [{
                "descricao": "a verificação automatizada falhou",
                "gravidade": "alta",
                "evidencia": self._redigir(testes.get("log") or testes.get("erro") or "", 10**6)[-800:],
                "correcao": "corrija os testes que falharam antes de reenviar"}]
            justificativa = (justificativa + " | verificação automatizada reprovou")[:1000]
        elif not testes.get("executado"):
            # Não confundir ausência de teste com aprovação. É bloqueio de validação, não bug do agente.
            aprovado = False
            bloquear = True
            problemas = list(problemas) + [{
                "descricao": "a verificação automatizada não foi executada; a entrega não pode ser aprovada",
                "gravidade": "alta",
                "evidencia": self._redigir(testes.get("erro") or "nenhum resultado de teste disponível", 10**6)[-800:],
                "correcao": "configure um comando de testes válido no Laboratório e execute a verificação"}]
            justificativa = (justificativa + " | bloqueada: testes não executados")[:1000]
        parecer = ("Aprovado. " if aprovado else "Reprovado. ") + justificativa
        for prob in problemas[:2]:
            if isinstance(prob, dict) and prob.get("correcao"):
                parecer += f" Corrigir: {str(prob['correcao'])[:200]}"
        self.mensagem("qualidade", t.get("cargo") or "programador", parecer, t.get("id", ""))
        return {"aprovado": aprovado, "bloquear": bloquear, "problemas": problemas[:8],
                "justificativa": justificativa, "testes": {k: testes.get(k) for k in
                                                          ("ok", "executado", "total", "falhas")}}

    @staticmethod
    def _instrucao_correcao(veredito: dict) -> str:
        linhas = []
        for prob in veredito.get("problemas", [])[:8]:
            if not isinstance(prob, dict):
                continue
            linhas.append(f"- [{prob.get('gravidade', '?')}] {str(prob.get('descricao', ''))[:300]}"
                          f"\n  Evidência: {str(prob.get('evidencia', ''))[:300]}"
                          f"\n  Correção esperada: {str(prob.get('correcao', ''))[:300]}")
        return "\n".join(linhas)[:3000]

    def _revisao_do_ceo(self, p: dict, timeout: float) -> None:
        """Antes da entrega, o CEO revisa o resultado e executa ele mesmo as melhorias que pedir.

        Cada melhoria vira uma tarefa real (mesma máquina de estados, mesma revisão de qualidade),
        executada pelo modelo do CEO. Limitado por `empresa_ceo_max_melhorias` para não virar loop.
        """
        max_ciclos = _cfg_int(self.cfg, "empresa_ceo_max_melhorias", 2, minimo=0, maximo=5)
        if max_ciclos <= 0:
            return
        for ciclo in range(1, max_ciclos + 1):
            if self._parar.is_set():
                return
            try:
                testes = self.lab.executar_testes("")
            except Exception as e:  # noqa: BLE001 — a revisão não pode derrubar o projeto
                testes = {"ok": False, "executado": False, "erro": self._redigir(e)}
            resumo_testes = json.dumps({k: testes.get(k) for k in
                                        ("ok", "executado", "comando", "total", "falhas")},
                                       ensure_ascii=False)
            resumo = json.dumps([{k: t.get(k) for k in ("titulo", "cargo", "modelo", "estado")}
                                 for t in p["tarefas"]], ensure_ascii=False)
            arquivos = sorted({str(a) for t in p["tarefas"] for a in (t.get("arquivos") or [])})
            try:
                r = self._chamar_executivo_com_json(
                    "ceo",
                    PROMPT_CEO_REVISAO % (p["objetivo"], "; ".join(p["criterios_sucesso"]),
                                          resumo[:4000], ", ".join(arquivos)[:1500] or "(não informado)",
                                          resumo_testes),
                    timeout)
            except ErroOpenCode as e:
                self.evento("aviso", f"revisão do CEO indisponível: {self._redigir(e, 300)}")
                return
            dados = r["json"] if isinstance(r.get("json"), dict) else {}
            melhorias = [m for m in (dados.get("melhorias") or []) if isinstance(m, dict)][:3]
            if bool(dados.get("aprovado")) or not melhorias:
                self.evento("ceo", f"CEO ({r['modelo']}) aprovou o resultado antes da entrega")
                return
            self.evento("ceo", f"CEO ({r['modelo']}) pediu {len(melhorias)} melhoria(s) antes de entregar")
            self.mensagem("ceo", "operacoes", "Antes da entrega, melhore: " + "; ".join(
                str(m.get("titulo") or m.get("descricao") or "")[:80] for m in melhorias))
            novas = self._montar_tarefas(melhorias, prefixo=f"c{ciclo}_")
            ceo = self._escolher_executivo("ceo")
            for t in novas:
                if self._parar.is_set():
                    return
                t["origem"] = "ceo"
                if ceo.get("modelo"):
                    t["modelo"] = ceo["modelo"]
                    t["motivo_modelo"] = "melhoria pedida e executada pelo modelo do CEO"
                p["tarefas"].append(t)
                self.transicionar(t, "planejada")
                self.transicionar(t, "aguardando_execucao")
                self._executar_e_revisar(p, t, timeout)
                if t["estado"] in ("bloqueada", "falha"):
                    self.evento("aviso", f"melhoria do CEO não concluída: {t['titulo'][:60]}")
            self._salvar()
        self.evento("ceo", f"limite de {max_ciclos} ciclo(s) de melhoria do CEO atingido")

    def _decisao_final(self, p: dict, timeout: float) -> None:
        resumo = json.dumps([{k: t[k] for k in ("titulo", "cargo", "modelo", "estado")}
                             for t in p["tarefas"]], ensure_ascii=False)
        if bool(self.cfg.get("empresa_aprovacao_humana", False)):
            if not self._definir_estado(p, "aguardando_aprovacao"):
                return
            self.evento("decisao", "entrega aguardando aprovação humana (configurado nos Ajustes)")
            self._salvar()
            return
        r = self._chamar_executivo_com_json(
            "ceo", PROMPT_CEO_FINAL % (p["objetivo"], "; ".join(p["criterios_sucesso"]), resumo),
            timeout)
        decisao = str(r["json"].get("decisao") or "").lower()
        aprovado = decisao.startswith("aprovar")
        p["decisao_final"] = {"origem": f"ceo ({r['modelo']})", "aprovado": aprovado,
                              "justificativa": str(r["json"].get("justificativa") or "")[:2000],
                              "quando": time.time()}
        if not self._definir_estado(p, "concluido" if aprovado else "rejeitado"):
            return
        self.evento("decisao", f"CEO {'aprovou' if aprovado else 'rejeitou'} a entrega")
        self.mensagem("ceo", "voce", ("Entrega aprovada. " if aprovado else "Entrega rejeitada. ")
                      + p["decisao_final"]["justificativa"])

    # ---------- leitura ----------

    @staticmethod
    def _resumo_projeto(p: dict) -> dict:
        return {"id": p["id"], "objetivo": p["objetivo"][:400], "estado": p["estado"],
                "criado": p["criado"], "fim": p.get("fim", 0.0),
                "tarefas": len(p.get("tarefas", [])),
                "concluidas": sum(1 for t in p.get("tarefas", []) if t["estado"] == "concluida")}

    def _escritorio(self) -> dict:
        """Estado REAL das salas: cada personagem reflete uma tarefa/etapa verdadeira."""
        p = self.projeto
        salas = {
            "ceo": {"nome": "Sala do CEO", "agentes": []},
            "operacoes": {"nome": "Sala de Operações", "agentes": []},
            "qualidade": {"nome": "Departamento de Qualidade", "agentes": []},
            "programacao": {"nome": "Área de Produção", "agentes": []},
            "reuniao": {"nome": "Sala de Reuniões", "agentes": []},
        }
        if not p:
            return {"salas": salas, "ativo": False}
        executivos = p.get("executivos", {})

        def agente(cargo, estado, tarefa=""):
            esc = executivos.get(cargo) or {}
            return {"cargo": cargo, "nome": CARGOS[cargo]["nome"],
                    "modelo": esc.get("modelo", ""), "estado": estado, "tarefa": tarefa}

        if p["estado"] == "planejando":
            salas["reuniao"]["agentes"] = [agente("ceo", "trabalhando", "definindo o resultado"),
                                           agente("operacoes", "trabalhando", "montando o plano")]
        elif p["estado"] in ("executando", "aguardando_aprovacao"):
            salas["ceo"]["agentes"] = [agente(
                "ceo", "trabalhando" if p["estado"] == "aguardando_aprovacao" else "supervisionando",
                "avaliando a entrega" if p["estado"] == "aguardando_aprovacao" else "acompanhando")]
            for t in p.get("tarefas", []):
                if t["estado"] in ("em_execucao", "em_correcao"):
                    salas["programacao"]["agentes"].append(
                        {"cargo": t["cargo"], "nome": CARGOS[t["cargo"]]["nome"],
                         "modelo": t.get("modelo", ""), "estado": "trabalhando",
                         "tarefa": t["titulo"]})
                elif t["estado"] == "aguardando_revisao":
                    salas["qualidade"]["agentes"].append(
                        agente("qualidade", "trabalhando", "revisando: " + t["titulo"][:80]))
                elif t["estado"] in ("pendente", "planejada", "aguardando_execucao"):
                    salas["operacoes"]["agentes"].append(
                        agente("operacoes", "aguardando", "fila: " + t["titulo"][:80]))
        return {"salas": salas, "ativo": p["estado"] in ESTADOS_PROJETO_ATIVOS}

    def resumo(self) -> dict:
        with self._trava:
            p = self.projeto
        return {"ok": True, "ativa": bool(self.cfg.get("empresa_ativa", True)),
                "modo_selecao": self.rh.modo(),
                "aprovacao_humana": bool(self.cfg.get("empresa_aprovacao_humana", False)),
                "projeto": ({**{k: p[k] for k in ("id", "objetivo", "pasta", "estado", "criado",
                                                  "inicio", "fim", "resultado_esperado",
                                                  "criterios_sucesso", "executivos",
                                                  "decisao_final", "erro")},
                             "tarefas": [_tarefa_json(t) for t in p["tarefas"]]} if p else None),
                "historico": list(self.historico),
                "escritorio": self._escritorio(),
                "eventos": list(self.eventos)[-80:],
                "conversas": [e for e in list(self.eventos) if e["tipo"] == "mensagem"][-80:]}
