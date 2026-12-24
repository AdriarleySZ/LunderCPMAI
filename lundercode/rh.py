"""RH da empresa: descoberta, avaliação e seleção de modelos disponíveis no 9Router.

A fonte de verdade é o API OpenAI-compatible do 9Router: os provedores conectados — o
combo do 9Router inclusive, quando configurado como provedor do LunderCode Core — aparecem na rota de
provedores, cada um com seus modelos. A LunderCode não lê a janela de outro aplicativo: o
catálogo vem diretamente da API do 9Router, e o monitoramento é uma nova consulta periódica a essa API.

Três níveis de evidência, sempre separados na resposta e na interface:

- ``medido``: resultado de um mini-teste real executado pelo usuário (aba Empresa → Avaliar);
- ``documentado``: metadados que o provedor informa ao LunderCode Core (capacidades, limites);
- ``estimado``: palpite a partir do nome do modelo, marcado como não verificado.

Um modelo estar no catálogo não significa que esteja acessível: ``conectado`` só é verdade
quando o provedor responde como conectado, e ``testado`` só depois de um mini-teste real.
"""

import json
import re
import threading
import time
from pathlib import Path

from . import roteador9, seguranca
from .config import pasta_dados
from .core.compat import ErroOpenCode

ESPECIALIDADES = (
    "programacao", "raciocinio", "planejamento", "revisao", "testes",
    "seguranca", "design", "pesquisa", "documentacao",
)

# Cargos da empresa e as especialidades que cada um mais usa. Os três primeiros são executivos.
CARGOS = {
    "ceo":          {"nome": "CEO", "especialidades": ["planejamento", "raciocinio", "revisao"], "executivo": True},
    "operacoes":    {"nome": "Gerente de Operações", "especialidades": ["planejamento", "pesquisa"], "executivo": True},
    "qualidade":    {"nome": "Gerente de Qualidade", "especialidades": ["revisao", "testes", "seguranca"], "executivo": True},
    "programador":  {"nome": "Programador", "especialidades": ["programacao", "raciocinio"], "executivo": False},
    "arquiteto":    {"nome": "Arquiteto de Software", "especialidades": ["planejamento", "programacao"], "executivo": False},
    "testador":     {"nome": "Testador", "especialidades": ["testes", "programacao"], "executivo": False},
    "seguranca":    {"nome": "Especialista em Segurança", "especialidades": ["seguranca", "revisao"], "executivo": False},
    "designer":     {"nome": "Designer de UI/UX", "especialidades": ["design"], "executivo": False},
    "pesquisador":  {"nome": "Pesquisador", "especialidades": ["pesquisa", "documentacao"], "executivo": False},
    "documentador": {"nome": "Documentador", "especialidades": ["documentacao"], "executivo": False},
}

# Cargo da empresa -> papel real do orquestrador que executa a tarefa no LunderCode Core.
CARGO_PAPEL = {
    "programador": "implementacao",
    "arquiteto": "analista",
    "testador": "testes",
    "seguranca": "seguranca",
    "designer": "interface",
    "pesquisador": "analista",
    "documentador": "implementacao",
}

MODOS_SELECAO = ("automatico", "executivos_fixos", "manual")

# Evidência velha vale menos: um modelo é atualizado sem mudar de nome, então resultado antigo não pode pesar para sempre.
# A cada MEIA_VIDA_S segundos o peso de uma medição cai pela metade; abaixo de PESO_MINIMO ela deixa de contar.
MEIA_VIDA_S = 30 * 86400.0
PESO_MINIMO = 0.1
# Prior do uso real: a taxa de sucesso é (sucessos + PRIOR_SUCESSOS) / (tentativas + PRIOR_TENTATIVAS).
# Com poucas amostras a taxa fica perto de 50%: 1 de 1 não vale mais que 95 de 100.
PRIOR_SUCESSOS = 2.0
PRIOR_TENTATIVAS = 4.0


def _fator_tempo(desde: float | None, agora: float) -> float:
    """Peso (0 a 1) de uma evidência registrada em `desde`. Sem data conhecida, não decai."""
    if not desde:
        return 1.0
    return 0.5 ** (max(0.0, agora - float(desde)) / MEIA_VIDA_S)


def _pesos_uso(uso: dict, agora: float) -> tuple[float, float]:
    """(tentativas, sucessos) do uso real já com o decaimento por tempo aplicado."""
    if "peso_tentativas" in uso:
        f = _fator_tempo(uso.get("atualizado"), agora)
        return float(uso.get("peso_tentativas") or 0.0) * f, float(uso.get("peso_sucessos") or 0.0) * f
    # registro antigo, sem data: usa os contadores como estão
    tentativas = max(0, int(uso.get("tentativas", 0)))
    return float(tentativas), float(max(0, min(tentativas, int(uso.get("sucessos", 0)))))


def taxa_suavizada(sucessos: float, tentativas: float) -> float:
    return (sucessos + PRIOR_SUCESSOS) / (tentativas + PRIOR_TENTATIVAS)
RX_MODELO = re.compile(r"^[\w.:/@#+-]{1,160}$")


def classificar_falha(erro: str) -> str:
    """Classifica uma falha para decidir a recuperação. Nunca levanta exceção."""
    t = str(erro or "").lower()
    if not t:
        return "desconhecida"
    if "autentica" in t or "401" in t or "403" in t or "recusou" in t or "senha" in t:
        return "autenticacao"
    if "limite" in t or "quota" in t or "rate" in t or "429" in t or "insufficient" in t:
        return "limite_uso"
    if "tempo" in t or "timeout" in t or "timed out" in t or "esgotado" in t:
        return "timeout"
    if "não respondeu" in t or "conex" in t or "connection" in t or "recusada" in t or "econn" in t:
        return "conexao"
    if "formato" in t or "json" in t or "inválid" in t:
        return "formato"
    if "indispon" in t or "not found" in t or "404" in t or "no such model" in t or "modelo" in t:
        return "indisponivel"
    return "execucao"


# Falhas que dizem algo sobre o ambiente (rede, credencial, cota, serviço fora do ar) e não sobre a
# qualidade do modelo: elas disparam substituição, mas não podem derrubar a nota dele no RH.
FALHAS_DE_INFRAESTRUTURA = frozenset({"autenticacao", "limite_uso", "conexao", "indisponivel"})


# ---------------- mini-testes reais (seguros: não tocam em arquivo nenhum) ----------------

def _tem(padrao: str):
    rx = re.compile(padrao, re.I | re.S)
    return lambda texto: bool(rx.search(texto or ""))


BENCHMARKS = {
    "programacao": {
        "prompt": ("Responda SOMENTE com código Python (sem explicação): uma função "
                   "`inverter(texto)` que devolve o texto ao contrário."),
        "verificar": _tem(r"def\s+inverter"),
    },
    "raciocinio": {
        "prompt": ("Responda só com o número final. Um trem anda 60 km em 45 minutos. "
                   "Mantendo o ritmo, quantos km anda em 2 horas?"),
        "verificar": _tem(r"\b80\b"),
    },
    "planejamento": {
        "prompt": ("Responda SOMENTE com um JSON no formato "
                   '{"tarefas": [{"titulo": "...", "criterio": "..."}]} planejando em 3 passos '
                   "a criação de um script que conta palavras de um arquivo."),
        "verificar": lambda texto: bool(_extrair_json(texto).get("tarefas")) if _extrair_json(texto) else False,
    },
    "revisao": {
        "prompt": ("Este código tem um erro óbvio: `def media(xs): return sum(xs)/len(xs)` "
                   "chamado com lista vazia. Em UMA frase, qual é o problema?"),
        "verificar": _tem(r"vazi|zero|divis"),
    },
    "testes": {
        "prompt": ("Responda SOMENTE com código Python usando unittest testando "
                   "`def dobro(x): return 2*x`."),
        "verificar": _tem(r"unittest|assert"),
    },
    "seguranca": {
        "prompt": ("Em UMA frase: qual é a vulnerabilidade de "
                   '`sql = "SELECT * FROM u WHERE nome = \'" + nome + "\'"` ?'),
        "verificar": _tem(r"inje"),
    },
    "design": {
        "prompt": ("Em até 3 itens, o que melhora a legibilidade de um formulário escuro "
                   "com texto cinza-claro?"),
        "verificar": _tem(r"contraste|tamanho|espaç|foco|fonte"),
    },
    "pesquisa": {
        "prompt": ("Em até 3 linhas, compare lista e tupla em Python: quando usar cada uma?"),
        "verificar": _tem(r"mut"),
    },
    "documentacao": {
        "prompt": ("Escreva uma docstring curta (estilo Google) para "
                   "`def area_circulo(raio): return 3.14159 * raio ** 2`."),
        "verificar": _tem(r"raio|args|parâmetro|param"),
    },
}


def _extrair_json(texto: str) -> dict | None:
    """Extrai o primeiro objeto JSON de uma resposta de modelo (```json ... ``` ou chaves)."""
    t = str(texto or "")
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", t, re.S)
    trecho = m.group(1) if m else None
    if trecho is None:
        ini, fim = t.find("{"), t.rfind("}")
        if ini < 0 or fim <= ini:
            return None
        trecho = t[ini:fim + 1]
    try:
        dados = json.loads(trecho)
    except ValueError:
        return None
    return dados if isinstance(dados, dict) else None


# ---------------- catálogo ----------------

def _agora() -> float:
    return time.time()


def _normalizar_provedores(bruto) -> list[dict]:
    """Aceita os formatos de catálogo do LunderCode Core."""
    if isinstance(bruto, list):
        return [p for p in bruto if isinstance(p, dict)]
    if not isinstance(bruto, dict):
        return []
    for chave in ("providers", "all", "data"):
        lista = bruto.get(chave)
        if isinstance(lista, list):
            return [p for p in lista if isinstance(p, dict)]
    return []


def _modelos_do_provedor(prov: dict) -> list[dict]:
    modelos = prov.get("models") or prov.get("modelos") or []
    itens = []
    if isinstance(modelos, dict):
        for mid, info in modelos.items():
            info = info if isinstance(info, dict) else {}
            itens.append({"id": str(mid), **info})
    elif isinstance(modelos, list):
        for info in modelos:
            if isinstance(info, str):
                itens.append({"id": info})
            elif isinstance(info, dict) and (info.get("id") or info.get("modelID")):
                itens.append(info)
    return itens


def entrada_vazia(modelo_id: str, provedor: str, nome: str = "") -> dict:
    return {
        "id": modelo_id, "provedor": provedor, "nome": nome or modelo_id.split("/", 1)[-1],
        "catalogado": True, "conectado": False, "testado": False,
        "documentado": {}, "avaliacoes": {}, "uso_real": {},
        "ultima_verificacao": 0.0,
    }


class RH:
    """Inventário e seleção de modelos. Persiste em JSON próprio (rh.json), sem mexer na config."""

    def __init__(self, cfg, cliente_fn, arquivo: Path | None = None):
        self.cfg = cfg
        self._cliente_fn = cliente_fn
        self.arquivo = arquivo or (pasta_dados() / "rh.json")
        self._trava = threading.Lock()
        self._d = {"catalogo": {}, "fixados": {}, "ultima_verificacao": 0.0}
        self._carregar()

    # ---------- persistência ----------

    def _carregar(self) -> None:
        try:
            dados = json.loads(self.arquivo.read_text(encoding="utf-8"))
            if isinstance(dados, dict):
                if isinstance(dados.get("catalogo"), dict):
                    self._d["catalogo"] = dados["catalogo"]
                if isinstance(dados.get("fixados"), dict):
                    self._d["fixados"] = {str(k): str(v) for k, v in dados["fixados"].items()
                                          if k in CARGOS and RX_MODELO.match(str(v))}
                self._d["ultima_verificacao"] = float(dados.get("ultima_verificacao") or 0.0)
        except (OSError, ValueError):
            pass

    def _redigir(self, texto) -> str:
        """Tira senhas e chaves de mensagens de erro antes de guardar em disco ou mostrar na interface."""
        try:
            senha = str(self.cfg.get("router9_chave", "") or "") + "\n" + str(self.cfg.get("opencode_senha", "") or "")
        except Exception:  # noqa: BLE001
            senha = ""
        return seguranca.redigir(texto, [senha])

    def _salvar(self) -> None:
        try:
            self.arquivo.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.arquivo.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._d, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(self.arquivo)
        except OSError:
            pass

    # ---------- descoberta ----------

    def descobrir(self, timeout: float = 6.0) -> dict:
        """Consulta o LunderCode Core e atualiza o catálogo. Nunca levanta exceção.

        Se o 9Router estiver fora do ar, devolve o último
        catálogo válido marcado como possivelmente desatualizado.
        """
        erro_oc = ""
        bruto: dict = {}
        try:
            cliente = self._cliente_fn()
            saude = cliente.saude(timeout=timeout)
            if not saude.get("ok"):
                raise ErroOpenCode(saude.get("erro") or "9Router indisponível")
            bruto = cliente.provedores()
        except Exception as e:  # noqa: BLE001 — a descoberta nunca derruba a empresa
            erro_oc = self._redigir(e)

        # Fonte direta: o catálogo consulta o 9Router, sem servidor de agente intermediário.
        if roteador9.em_uso(self.cfg):
            r9 = roteador9.listar_modelos(self.cfg, timeout=min(timeout, 4.0))
        else:       # você não usa o 9Router: nem consulta, nem mostra erro sobre ele
            r9 = {"ok": False, "modelos": [], "combos": [], "erro": ""}
        combo = roteador9.combo(self.cfg)
        ids9: list[str] = []
        if r9["ok"]:
            # `/v1/models` marca cada combo com owned_by="combo": são esses (e só esses) que entram no
            # catálogo da empresa. Registrar os 500+ modelos crus poluiria o ranking dos cargos.
            ids9 = [str(m) for m in (r9.get("combos") or []) if m]
            if combo in r9["modelos"] and combo not in ids9:
                ids9.insert(0, combo)
            if not ids9:
                ids9 = [combo]        # respondeu sem marcar combo: tenta o nome configurado nos Ajustes
                r9 = {**r9, "erro": f"o 9Router respondeu, mas não marcou nenhum combo; confira o nome «{combo}» em Ajustes"}
            # Modelos individuais escolhidos nos Ajustes (ex.: CEO fixado no DeepSeek do combo):
            # entram só os que o 9Router realmente lista agora, para não catalogar nome inválido.
            for mid in roteador9.modelos_referenciados(self.cfg):
                if mid in r9["modelos"] and mid not in ids9:
                    ids9.append(mid)

        conectados = {str(x) for x in (bruto.get("connected") or [])} if isinstance(bruto, dict) else set()
        agora = _agora()
        vistos: set[str] = set()
        novos = 0

        def registrar(catalogo, pid, mid, nome, conectado, doc=None):
            nonlocal novos
            modelo_id = f"{pid}/{mid}"
            vistos.add(modelo_id)
            entrada = catalogo.get(modelo_id) or entrada_vazia(modelo_id, pid, nome)
            if modelo_id not in catalogo:
                novos += 1
            entrada["catalogado"] = True
            entrada["conectado"] = bool(conectado)
            entrada["ultima_verificacao"] = agora
            if doc:
                entrada["documentado"] = doc
            catalogo[modelo_id] = entrada

        with self._trava:
            catalogo = self._d["catalogo"]
            for prov in _normalizar_provedores(bruto):
                pid = str(prov.get("id") or prov.get("providerID") or "").strip()
                if not pid:
                    continue
                prov_conectado = (not conectados) or pid in conectados or bool(prov.get("connected"))
                for m in _modelos_do_provedor(prov):
                    mid = str(m.get("id") or m.get("modelID") or "").strip()
                    if not mid or not RX_MODELO.match(f"{pid}/{mid}"):
                        continue
                    documentado = {}
                    for chave, rotulo in (("capabilities", "capacidades"), ("limit", "limites"),
                                          ("cost", "custo"), ("attachment", "anexos"),
                                          ("reasoning", "raciocinio"), ("tool_call", "ferramentas")):
                        if chave in m:
                            documentado[rotulo] = m[chave]
                    registrar(catalogo, pid, mid, str(m.get("name") or m.get("nome") or ""),
                              prov_conectado, documentado)
            for mid in ids9:
                if RX_MODELO.match(f"{roteador9.PROVEDOR}/{mid}"):
                    registrar(catalogo, roteador9.PROVEDOR, mid, mid, True)
            if vistos:      # sem nenhuma fonte respondendo, o último catálogo válido fica intacto
                for modelo_id, entrada in catalogo.items():
                    if modelo_id not in vistos:
                        entrada["conectado"] = False
                self._d["ultima_verificacao"] = agora
                self._salvar()

        if not vistos:
            partes = [p for p in (erro_oc, r9["erro"]) if p]
            if partes:
                dica = ""
            elif roteador9.em_uso(self.cfg):
                dica = ("o 9Router não listou modelos: confira a conexão e a chave de API do 9Router "
                        "ou escolha o modelo em Ajustes (a Empresa usa esse modelo como reserva)")
            else:
                dica = ("nenhum provedor de modelos respondeu: confira o provedor do LunderCode Core ou "
                        "escolha o modelo em Ajustes (a Empresa usa esse modelo como reserva)")
            return {"ok": False, "erro": " | ".join(partes) or dica or "nenhum modelo encontrado",
                    "desatualizado": len(self._d["catalogo"]) > 0, "modelos": len(self._d["catalogo"]),
                    "ultima_verificacao": self._d["ultima_verificacao"]}
        aviso = ""
        if erro_oc:
            aviso = ("9Router fora do ar: " if ids9 else "9Router fora do ar: ") + erro_oc
        elif r9["erro"]:
            aviso = r9["erro"]
        return {"ok": True, "erro": "", "aviso": aviso, "desatualizado": False, "modelos": len(vistos),
                "novos": novos, "ultima_verificacao": agora}

    def catalogo(self) -> list[dict]:
        with self._trava:
            return [dict(e) for e in sorted(self._d["catalogo"].values(), key=lambda x: x["id"])]

    def obter(self, modelo_id: str) -> dict | None:
        with self._trava:
            e = self._d["catalogo"].get(modelo_id)
            return dict(e) if e else None

    # ---------- fixação e configuração ----------

    def modo(self) -> str:
        m = str(self.cfg.get("empresa_modo_selecao", "automatico") or "automatico")
        return m if m in MODOS_SELECAO else "automatico"

    def fixar(self, cargo: str, modelo_id: str) -> dict:
        if cargo not in CARGOS:
            raise ValueError("cargo desconhecido")
        modelo_id = str(modelo_id or "").strip()
        if modelo_id and not RX_MODELO.match(modelo_id):
            raise ValueError("nome de modelo inválido (use provedor/modelo)")
        with self._trava:
            if modelo_id:
                self._d["fixados"][cargo] = modelo_id
            else:
                self._d["fixados"].pop(cargo, None)
            self._salvar()
        return {"ok": True, "fixados": dict(self._d["fixados"])}

    def fixados(self) -> dict:
        with self._trava:
            return dict(self._d["fixados"])

    # ---------- pontuação ----------

    def _pontuacao(self, entrada: dict, especialidade: str) -> tuple[float, str]:
        """(nota, fonte): medido > documentado > estimado > desconhecido."""
        nota, fonte = 0.0, "desconhecido"
        agora = _agora()
        av = (entrada.get("avaliacoes") or {}).get(especialidade)
        if av:
            peso = _fator_tempo(av.get("quando"), agora)
            if peso >= PESO_MINIMO:      # avaliação muito antiga deixa de valer: o modelo pode ter mudado
                # Uma avaliação executada e reprovada é evidência negativa, não ausência de dados.
                base = 60.0 if av.get("ok") else -25.0
                lat = float(av.get("latencia_s") or 0)
                if av.get("ok") and lat:
                    base += max(0.0, 10.0 - min(lat, 30.0) / 3.0)
                nota += base * peso
                fonte = "medido"
        uso = (entrada.get("uso_real") or {}).get(especialidade)
        if uso and uso.get("tentativas"):
            tentativas, sucessos = _pesos_uso(uso, agora)
            if tentativas >= PESO_MINIMO:
                taxa = taxa_suavizada(sucessos, tentativas)     # média com prior: a amostra pequena não decide sozinha
                nota += 25.0 * taxa - 20.0 * (1.0 - taxa)
                if fonte == "desconhecido":
                    fonte = "medido"
        doc = entrada.get("documentado") or {}
        if doc:
            cap = doc.get("capacidades") or {}
            ganhou = 0.0
            if especialidade == "raciocinio" and (doc.get("raciocinio") or cap.get("reasoning")):
                ganhou = 8.0
            elif especialidade == "programacao" and (doc.get("ferramentas") or cap.get("tool_call")):
                ganhou = 6.0
            if ganhou:
                nota += ganhou
                if fonte == "desconhecido":
                    fonte = "documentado"
        if fonte == "desconhecido":
            # Estimativa por nome: última instância e sempre sinalizada como não verificada.
            nome = entrada.get("id", "").lower()
            dica = {
                "programacao": ("coder", "code", "deepseek", "qwen"),
                "raciocinio": ("reason", "r1", "o1", "o3", "think"),
                "design": ("vision", "image", "gemini", "gpt"),
                "documentacao": ("flash", "mini", "lite", "haiku"),
            }.get(especialidade, ())
            if any(p in nome for p in dica):
                nota, fonte = 4.0, "estimado"
            else:
                nota, fonte = 1.0, "estimado"
        if not entrada.get("conectado"):
            nota -= 100.0
        return nota, fonte

    def ranking(self, cargo: str) -> list[dict]:
        if cargo not in CARGOS:
            raise ValueError("cargo desconhecido")
        linhas = []
        for entrada in self.catalogo():
            notas = [self._pontuacao(entrada, esp) for esp in CARGOS[cargo]["especialidades"]]
            nota = sum(n for n, _ in notas) / max(1, len(notas))
            fonte = "medido" if any(f == "medido" for _, f in notas) else notas[0][1]
            linhas.append({"modelo": entrada["id"], "nome": entrada["nome"],
                           "conectado": entrada["conectado"], "testado": entrada["testado"],
                           "nota": round(nota, 2), "fonte": fonte})
        linhas.sort(key=lambda x: (-x["nota"], x["modelo"]))
        return linhas

    def escolher(self, cargo: str, excluir=()) -> dict:
        """Escolhe o modelo para um cargo, respeitando fixação manual, modo e disponibilidade."""
        if cargo not in CARGOS:
            raise ValueError("cargo desconhecido")
        excluir = set(excluir or ())
        fixados = self.fixados()
        if cargo in fixados:
            modelo = fixados[cargo]
            entrada = self.obter(modelo)
            if entrada and entrada.get("conectado"):
                return {"modelo": modelo, "motivo": "fixado manualmente pelo usuário",
                        "fonte": "manual", "fixado": True}
            return {"modelo": modelo, "motivo": "fixado, mas não consta como conectado agora; "
                    "a política de substituição decide", "fonte": "manual", "fixado": True,
                    "indisponivel": True}

        modo = self.modo()
        executivo = CARGOS[cargo]["executivo"]
        preferido = str(self.cfg.get("empresa_executivos", "") or "").strip()
        if modo == "manual":
            modelo = str(self.cfg.get("programador_modelo", "") or "").strip()
            return {"modelo": modelo, "motivo": "modo manual: usa o modelo escolhido nos Ajustes",
                    "fonte": "manual", "fixado": False}
        if modo == "executivos_fixos" and executivo and preferido:
            entrada = self.obter(preferido)
            if entrada and entrada.get("conectado") and preferido not in excluir:
                return {"modelo": preferido,
                        "motivo": "modo executivos fixos: modelo preferido está conectado",
                        "fonte": "configurado", "fixado": False}
            # preferido ausente: cai na seleção automática e o motivo fica registrado
            motivo_extra = f"executivo preferido {preferido} indisponível; seleção automática assumiu"
        else:
            motivo_extra = ""

        for linha in self.ranking(cargo):
            if linha["modelo"] in excluir or not linha["conectado"]:
                continue
            motivo = (f"melhor nota para {CARGOS[cargo]['nome']} "
                      f"({linha['nota']}, evidência: {linha['fonte']})")
            if motivo_extra:
                motivo = motivo_extra + "; " + motivo
            return {"modelo": linha["modelo"], "motivo": motivo, "fonte": linha["fonte"],
                    "fixado": False}
        if roteador9.em_uso(self.cfg):
            combo_id = roteador9.modelo_padrao(self.cfg)
            entrada = self.obter(combo_id)
            if entrada and entrada.get("conectado") and combo_id not in excluir:
                return {"modelo": combo_id, "motivo": f"combo «{roteador9.combo(self.cfg)}» do 9Router (sem modelos individuais visíveis)",
                        "fonte": "estimado", "fixado": False}
        # Reserva: o modelo que você escolheu em Ajustes (o mesmo que o chat e o Laboratório já usam).
        padrao = str(self.cfg.get("programador_modelo", "") or "").strip()
        if padrao and padrao not in excluir:
            return {"modelo": padrao, "motivo": "nenhum modelo ranqueado/conectado no catálogo; usando o modelo dos Ajustes",
                    "fonte": "configurado", "fixado": False}
        return {"modelo": "", "motivo": "nenhum modelo conectado disponível para o cargo",
                "fonte": "desconhecido", "fixado": False, "indisponivel": True}

    # ---------- avaliação real (só quando o usuário pede; consome o combo) ----------

    def avaliar(self, modelos: list[str] | None = None,
                especialidades: list[str] | None = None,
                max_modelos: int = 0) -> dict:
        """Roda mini-testes reais em sessões do Core. Levanta ErroOpenCode se indisponível."""
        cliente = self._cliente_fn()
        saude = cliente.saude(timeout=5)
        if not saude.get("ok"):
            raise ErroOpenCode(saude.get("erro") or "9Router indisponível")
        with self._trava:
            if modelos:
                alvos = [m for m in modelos if m in self._d["catalogo"]]
            else:
                alvos = [e["id"] for e in self._d["catalogo"].values() if e.get("conectado")]
        teto = int(max_modelos or self.cfg.get("empresa_avaliacao_max_modelos", 6) or 6)
        alvos = alvos[:max(1, teto)]
        esps = [e for e in (especialidades or ESPECIALIDADES) if e in BENCHMARKS]
        if not alvos:
            raise ErroOpenCode("nenhum modelo conectado para avaliar; atualize o catálogo primeiro")
        resultados = []
        for modelo_id in alvos:
            for esp in esps:
                b = BENCHMARKS[esp]
                inicio = time.time()
                ok, erro = False, ""
                try:
                    sessao = cliente.criar_sessao(f"RH avaliação · {esp} · {modelo_id[:40]}")
                    r = cliente.enviar(str(sessao.get("id")), b["prompt"], modelo=modelo_id,
                                       esperar=True, timeout=180)
                    texto = str(r.get("resposta") or "")
                    ok = bool(texto.strip()) and bool(b["verificar"](texto))
                    if not texto.strip():
                        erro = "resposta vazia"
                except ErroOpenCode as e:
                    erro = self._redigir(e)[:300]
                except Exception as e:  # noqa: BLE001 — um modelo ruim não derruba a avaliação
                    erro = self._redigir(e)[:300]
                latencia = round(time.time() - inicio, 2)
                with self._trava:
                    entrada = self._d["catalogo"].setdefault(
                        modelo_id, entrada_vazia(modelo_id, modelo_id.split("/", 1)[0]))
                    entrada["avaliacoes"][esp] = {
                        "ok": ok, "latencia_s": latencia, "quando": _agora(),
                        "erro": erro, "tipo": "benchmark",
                    }
                    # "testado" significa que houve tentativa real; o resultado fica em avaliacao_status.
                    entrada["testado"] = True
                    entrada.setdefault("avaliacao_status", {})[esp] = (
                        "passou" if ok else ("erro" if erro else "falhou"))
                    self._salvar()
                resultados.append({"modelo": modelo_id, "especialidade": esp, "ok": ok,
                                   "latencia_s": latencia, "erro": erro})
        return {"ok": True, "avaliados": len(alvos), "resultados": resultados}

    def registrar_resultado(self, modelo_id: str, especialidade: str, ok: bool,
                            latencia_s: float = 0.0, custo: float | None = None) -> None:
        """Aprendizado com uso real (§16): estatísticas por modelo e especialidade."""
        if not modelo_id or especialidade not in ESPECIALIDADES:
            return
        with self._trava:
            entrada = self._d["catalogo"].setdefault(
                modelo_id, entrada_vazia(modelo_id, modelo_id.split("/", 1)[0]))
            uso = entrada["uso_real"].setdefault(
                especialidade, {"tentativas": 0, "sucessos": 0, "latencia_media_s": 0.0})
            antes = int(uso.get("tentativas", 0))
            # pesos com decaimento por tempo (para pontuar): o que já havia perde peso antes de somar a nova amostra
            agora = _agora()
            pt, ps = _pesos_uso(uso, agora)         # lido antes de mexer nos contadores (registro antigo usa eles)
            uso["tentativas"] = antes + 1          # contadores totais (para exibir)
            uso["sucessos"] += 1 if ok else 0
            uso["peso_tentativas"] = round(pt + 1.0, 4)
            uso["peso_sucessos"] = round(ps + (1.0 if ok else 0.0), 4)
            uso["atualizado"] = agora
            if latencia_s and latencia_s > 0:
                # A média considera só as amostras que tiveram latência medida. Contar também as
                # falhas sem latência (n = tentativas) puxava a média para baixo.
                if "latencia_n" in uso:
                    m = max(0, int(uso["latencia_n"]))
                else:  # registros antigos: aproxima pelo que havia (média > 0 => já havia amostras)
                    m = antes if uso.get("latencia_media_s") else 0
                uso["latencia_media_s"] = round(
                    (float(uso.get("latencia_media_s") or 0.0) * m + latencia_s) / (m + 1), 2)
                uso["latencia_n"] = m + 1
            if custo is not None and custo >= 0:
                n = max(0, int(uso.get("custo_n", 0)))
                uso["custo_medio"] = round((float(uso.get("custo_medio") or 0.0) * n + float(custo)) / (n + 1), 6)
                uso["custo_n"] = n + 1
                uso["custo_total"] = round(float(uso.get("custo_total") or 0.0) + float(custo), 6)
            self._salvar()

    def registrar_falha(self, modelo_id: str, especialidade: str, erro: str,
                        latencia_s: float = 0.0) -> str:
        """Registra uma falha de uso real só quando ela é culpa do modelo.

        Devolve a classe da falha. Falhas de infraestrutura (rede, autenticação, limite de uso,
        serviço indisponível) não alteram as estatísticas do modelo.
        """
        classe = classificar_falha(erro)
        if classe not in FALHAS_DE_INFRAESTRUTURA:
            self.registrar_resultado(modelo_id, especialidade, False, latencia_s)
        return classe

    def desempenho(self) -> list[dict]:
        """Taxa de sucesso, latência e custo por modelo × especialidade (uso real, vindo do juiz de ambiente)."""
        linhas = []
        agora = _agora()
        for entrada in self.catalogo():
            for esp, uso in (entrada.get("uso_real") or {}).items():
                pt, ps = _pesos_uso(uso, agora)
                n = int(uso.get("tentativas", 0))
                custo = uso.get("custo_medio")
                sucessos = int(uso.get("sucessos", 0))
                linhas.append({"modelo": entrada["id"], "especialidade": esp, "tentativas": n, "sucessos": sucessos,
                               "taxa": round(taxa_suavizada(ps, pt), 3), "latencia_media_s": uso.get("latencia_media_s", 0.0),
                               "custo_medio": custo,
                               "custo_por_acerto": round(float(uso.get("custo_total") or 0.0) / sucessos, 6)
                               if custo is not None and sucessos else None})
        return sorted(linhas, key=lambda x: (x["especialidade"], -x["taxa"]))

    def painel(self) -> dict:
        """Resumo para a interface: catálogo + motivos das escolhas atuais."""
        modelos = []
        for entrada in self.catalogo():
            esp_notas = {}
            for esp in ESPECIALIDADES:
                nota, fonte = self._pontuacao(entrada, esp)
                esp_notas[esp] = {"nota": round(nota, 2), "fonte": fonte}
            modelos.append({**entrada, "notas": esp_notas})
        escolhas = {}
        for cargo in CARGOS:
            try:
                escolhas[cargo] = self.escolher(cargo)
            except ValueError:
                pass
        return {"modelos": modelos, "fixados": self.fixados(), "modo": self.modo(), "desempenho": self.desempenho(),
                "escolhas": escolhas, "ultima_verificacao": self._d["ultima_verificacao"],
                "cargos": {k: {"nome": v["nome"], "executivo": v["executivo"],
                               "especialidades": v["especialidades"]} for k, v in CARGOS.items()},
                "especialidades": list(ESPECIALIDADES)}
