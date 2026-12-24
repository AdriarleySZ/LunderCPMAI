"""Entende pedidos em português que controlam a própria LunderCode (abrir terminais, trocar de aba etc.)."""

import re
import unicodedata

_NAVEGACAO = {
    "chat": "chat", "conversa": "chat", "painel": "ajustes", "dashboard": "ajustes",
    "ajustes": "ajustes", "configuracoes": "ajustes", "terminal": "terminal",
    "brain": "brain", "memoria": "brain", "memorias": "brain",
    "modelo": "ajustes", "modelos": "ajustes", "agente": "agente", "agentes": "agente",
}
_VERBO_ABRIR = r"(?:abr\w*|inici\w*|execut\w*|lanc\w*|lig\w*|chama\w*|rod\w*)"


def normalizar(s: str) -> str:
    """Minúsculas e sem acentos, mantendo o mesmo tamanho (para mapear posições no texto original)."""
    return "".join(unicodedata.normalize("NFD", c)[0] for c in s).lower()


def interpretar(texto: str) -> dict | None:
    """Devolve {'acao': ..., 'fala': ...} ou None se for uma conversa comum."""
    n = normalizar(texto)
    m = re.match(r"^\s*(?:(?:ei|oi|ola)\s+)?(?:lundercode(?:\s+one)?|edite|edit)[\s,.!:;-]*", n)
    corte = m.end() if m else 0
    s = n[corte:]
    if not s.strip():
        return None

    # Freebuff foi removido como integração especial; não tente tratá-lo como aplicativo do sistema.
    if re.search(r"\bfreebuff\b", s):
        return None

    if re.search(r"\b(?:abr\w*|inici\w*|lanc\w*)\s+(?:o\s+|um\s+|uma\s+)?(?:novo\s+|nova\s+)?"
                 r"(?:terminal|powershell|prompt|cmd|console)\b", s):
        return {"acao": "terminal", "fala": "Abrindo um terminal."}

    m = re.search(r"\b(?:abr\w*|mostr\w*|v[a]\w*\s+para|ir\s+para|troc\w+\s+para)\s+(?:a\s+|o\s+|na\s+|no\s+|as\s+|os\s+)?"
                  r"(?:aba\s+(?:de\s+|do\s+|da\s+)?)?(?P<p>chat|conversa|painel|dashboard|ajustes|configuracoes|brain|memoria|memorias|modelo|modelos|agente|agentes)\b", s)
    if m:
        return {"acao": "ir", "pagina": _NAVEGACAO[m.group("p")], "fala": "Aqui está."}

    if re.search(r"\bmodelo\s+automatico\b", s):
        return {"acao": "modelo", "modelo": "", "fala": "Voltei para o modelo automático."}
    m = re.search(r"\b(?:usar|use|troc\w+|mud\w+|selecion\w+|escolh\w+)\s+(?:o\s+|para\s+o\s+|para\s+)?modelo\s+"
                  r"(?:para\s+)?(?P<m>[\w.:/-]+)", s)
    if m:
        return {"acao": "modelo", "modelo": texto[corte + m.start("m"): corte + m.end("m")], "fala": "Modelo trocado."}

    if re.search(r"\b(?:nova\s+conversa|limpar\s+(?:a\s+)?conversa|esquec\w+\s+tudo)\b", s):
        return {"acao": "limpar", "fala": "Conversa limpa."}

    m = re.search(r"\b(?:baix\w+|instal\w+)\s+(?:o\s+)?modelo\s+(?P<m>[\w.:/-]+)", s)
    if m:
        return {"acao": "baixar", "modelo": texto[corte + m.start("m"): corte + m.end("m")], "fala": "Baixando o modelo."}

    if re.search(r"\b(?:list\w+|mostr\w+|quais)\s+(?:sao\s+)?(?:os\s+)?modelos\b", s):
        return {"acao": "ir", "pagina": "ajustes", "fala": "Estes são os modelos."}
    return _imagem(s, texto, corte) or _pesquisa(s, texto, corte) or _janelas(s, texto, corte)


# ---- gerar imagem ("crie uma imagem de um dragão azul") ----
_IMG = re.compile(r"^\s*(?:(?:voce\s+)?(?:pode|podia|consegue)\s+)?(?:ger\w+|cri\w+|faca|faz|fazer|desenh\w+|monte|produz\w*)\s+"
                  r"(?:para mim\s+|pra mim\s+)?(?:uma?\s+|umas\s+)?(?:nova\s+)?(?:imagem|foto|fotografia|ilustracao|arte|logo|logotipo|icone|wallpaper|desenho|figura)\s*(?P<r>.*)$")
_IMG_TECNICA = re.compile(r"^(?:de\s+)?(?:docker|container|disco|iso|vm|maquina virtual|backup|sistema)\b")


def _imagem(s: str, texto: str, corte: int) -> dict | None:
    m = _IMG.match(s)
    if not m:
        m2 = re.match(r"^\s*desenh\w+\s+(?P<r>.{4,})$", s)      # "desenhe um dragão"
        if not m2:
            return None
        ini, fim = m2.start("r"), m2.end("r")
    else:
        ini, fim = m.start("r"), m.end("r")
    q = texto[corte + ini: corte + fim]
    q = re.sub(r"(?i)^\s*(?:de|do|da|com|sobre|para|pra|que (?:mostre|tenha|seja))\s+", "", q.strip())
    q = re.sub(r"(?i)\b(?:por favor|pfv|pf)\b", " ", q)
    q = re.sub(r"\s+", " ", q).strip(" .,:;!?")
    if len(q) < 4 or _IMG_TECNICA.match(normalizar(q)):
        return None
    return {"acao": "gerar_imagem", "descricao": q[:600], "fala": "Gerando a imagem…"}


# ---- pesquisa na internet ("pesquise no google formas de X", "procure projetos open source de Y na internet") ----
_ONDE = r"(?:\s+(?:no|na|em|pelo|pela)\s+(?:google|web|internet|net|github|duckduckgo|navegador))"
_PESQ_FORTE = re.compile(r"^\s*(?:(?:voce\s+)?(?:pode|podia|consegue)\s+)?(?:pesquis\w+|googl\w+)\s+(?P<r>.+)$")
_PESQ_FRACA = re.compile(r"^\s*(?:(?:voce\s+)?(?:pode|podia|consegue)\s+)?(?:bus[cq]\w+|procur\w+|ach\w+|encontr\w+)\s+(?P<r>.+)$")
_ABERTO = re.compile(r"\b(?:open\s?-?source|opensource|codigo\s+aberto|github|gratuit\w+|de graca)\b")
_WEB = re.compile(r"\b(?:no|na|em|pelo|pela)\s+(?:google|web|internet|net|github|duckduckgo)\b|\bonline\b|\bna rede\b")


def _pesquisa(s: str, texto: str, corte: int) -> dict | None:
    m = _PESQ_FORTE.match(s)
    if not m:
        m = _PESQ_FRACA.match(s)
        if not m or not (_WEB.search(m.group("r")) or _ABERTO.search(m.group("r"))):
            return None
    ini, fim = m.start("r"), m.end("r")
    q = texto[corte + ini: corte + fim]
    q = re.sub(r"(?i)\b(?:no|na|em|pelo|pela)\s+(?:google|web|internet|net|duckduckgo|github)\b", " ", q)
    q = re.sub(r"(?i)\b(?:por favor|pfv|pf)\b", " ", q)
    q = re.sub(r"(?i)^\s*(?:para mim|pra mim|por mim)?\s*(?:sobre|por|a respeito de)?\s+", "", q)
    q = re.sub(r"\s+", " ", q).strip(" .,:;!?")
    if len(q) < 4 or normalizar(q).split()[0] in _INTERNAS | {"arquivo", "arquivos", "pasta"}:
        return None
    return {"acao": "pesquisar", "consulta": q[:200], "aberto": bool(_ABERTO.search(normalizar(q))), "fala": f"Pesquisando: {q[:80]}"}


# ---- controle de janelas e programas do computador ----
_INTERNAS = {"chat", "conversa", "painel", "dashboard", "aba", "terminal", "ajustes", "configuracoes", "lundercode", "edite",
             "agentes", "agente", "modelo", "modelos", "projeto", "codigo", "tudo", "isso", "isto", "ele", "ela", "voce",
             "claude", "brain", "memoria", "memorias"}
_OPS = (
    ("encerrar", r"(?:encerr\w+|mat\w+|finaliz\w+|derrub\w+)"),
    ("minimizar", r"(?:minimiz\w+|esconde\w*)"),
    ("maximizar", r"(?:maximiz\w+|expand\w+)"),
    ("restaurar", r"(?:restaur\w+|desminimiz\w+)"),
    ("fechar", r"(?:fech\w+)"),
    ("focar", r"(?:foc\w+\s+(?:em|no|na)|traz\w*|coloc\w+\s+na\s+frente)"),
)
_FALAS = {"encerrar": "Encerrando", "minimizar": "Minimizando", "maximizar": "Maximizando", "restaurar": "Restaurando",
          "fechar": "Fechando", "focar": "Trazendo para frente"}


def _limpa_alvo(r: str) -> str | None:
    r = re.sub(r"\b(?:para|pra)\s+(?:a\s+)?frente\b", " ", r)
    r = re.sub(r"\b(?:por favor|pfv|pf|agora|ai|ae)\b", " ", r)
    r = re.sub(r"[^\w .+-]", " ", r)
    r = re.sub(r"\s+", " ", r).strip()
    r = re.sub(r"^(?:(?:o|a|os|as|um|uma|esse|essa|meu|minha|do|da|no|na|programa|app|aplicativo|janela|tarefa)\s+)+", "", r).strip()
    if len(r) < 3 or len(r) > 40 or r.split()[0] in _INTERNAS:
        return None
    return r


def _janelas(s: str, texto: str, corte: int) -> dict | None:
    if re.search(r"\b(?:o\s+que\s+(?:esta|ta)\s+aberto|quais\s+(?:programas|janelas|apps|aplicativos|tarefas)\s+(?:estao\s+)?(?:abert\w+|rodando)|"
                 r"list\w+\s+(?:as\s+|os\s+)?(?:janelas|programas|apps|aplicativos|tarefas)|"
                 r"mostr\w+\s+(?:as\s+|os\s+)?(?:janelas|programas|apps|aplicativos|tarefas)\s+abert\w+)", s):
        return {"acao": "janela_listar", "fala": "Vou ver o que está aberto."}
    for op, pad in _OPS:
        m = re.match(rf"^\s*(?:(?:voce\s+)?(?:pode|podia|consegue)\s+)?{pad}\s+(?P<r>.+)$", s)
        if m:
            alvo = _limpa_alvo(m.group("r"))
            return {"acao": "janela", "operacao": op, "alvo": alvo, "fala": f"{_FALAS[op]} {alvo}."} if alvo else None
    m = re.match(rf"^\s*{_VERBO_ABRIR}\s+(?P<r>.+)$", s)
    if m:
        alvo = _limpa_alvo(m.group("r"))
        if alvo and not re.search(r"\b(?:modelo|projeto|aba|conversa)\b", alvo):
            if alvo in {"openjarvis", "ollama"}:
                return None
            return {"acao": "abrir_app", "alvo": alvo, "fala": f"Abrindo {alvo}."}
    return None
