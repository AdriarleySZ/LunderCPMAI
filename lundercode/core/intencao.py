"""Intenção do pedido: «crie/faça um arquivo» e recuperação de código devolvido só em texto.

Tudo aqui é função pura (sem rede, sem disco), para poder ser testada sem o 9Router.

- `pede_arquivo(texto)`: o pedido do usuário é para CRIAR ou ALTERAR um arquivo/programa?
  Decide se o chat comum sobe para o LunderCode Core (que tem ferramentas) e se vale insistir quando o
  modelo responde só com o código em texto.
- `extrair_blocos(texto, pedido)`: blocos de código de uma resposta, com o nome do arquivo de cada um.
"""
from __future__ import annotations

import re

# Mensagem enviada ao modelo quando ele devolveu o código em texto em vez de gravar o arquivo.
LEMBRETE_FERRAMENTA = (
    "Você ainda não gravou nenhum arquivo. Não me mostre o código no chat: chame AGORA a ferramenta write_file "
    "(path relativo ao workspace e o conteúdo COMPLETO do arquivo). Se faltar um detalhe, assuma um padrão razoável "
    "e diga qual foi. Depois de gravar, responda em uma ou duas frases dizendo exatamente quais arquivos criou."
)

_VERBOS = (r"fa[çc]a|faz|fazer|fa[çc]o|crie|cria|criar|gere|gera|gerar|monte|monta|montar|escreva|escreve|escrever|"
           r"programe|programar|desenvolva|desenvolver|implemente|implementar|construa|construir|codifique|"
           r"salve|salvar|edite|editar|altere|alterar|modifique|modificar|atualize|atualizar|corrija|corrigir|"
           r"adicione|adicionar|ajuste|ajustar|refatore|refatorar|"
           r"make|create|build|write|generate|implement|fix|edit|update")
_ALVOS = (r"html5?|css|javascript|js|typescript|ts|python|py|java|kotlin|c\+\+|c#|rust|golang|php|sql|bash|shell|"
          r"powershell|json|yaml|yml|xml|csv|markdown|md|txt|arquivos?|pasta|p[aá]gina|p[aá]ginas|site|website|"
          r"landing|app|aplicativo|aplica[cç][aã]o|programa|c[oó]digo|script|jogo|game|calculadora|api|bot|"
          r"extens[aã]o|componente|projeto|readme|index|file|files|page|website|program|code|snippet")
# Se o objeto do verbo for um destes, o pedido é de TEXTO («faça um resumo do arquivo»), não de arquivo.
_TEXTUAIS = (r"resumo|resumos|explica[cç][aã]o|an[aá]lise|tradu[cç][aã]o|lista|texto|e-?mail|reda[cç][aã]o|poema|"
             r"hist[oó]ria|resposta|coment[aá]rio|descri[cç][aã]o|ideia|ideias|plano|piada|receita|mensagem|"
             r"summary|explanation|translation|essay|joke|recipe")
_EXTENSOES = (r"html?|css|js|jsx|ts|tsx|py|java|kt|kts|c|h|cpp|hpp|cs|rs|go|php|rb|sql|sh|bat|ps1|json|ya?ml|xml|"
              r"csv|md|txt|toml|ini|cfg|gradle|vue|svelte|lua")

_RE_VERBO = re.compile(r"\b(?:" + _VERBOS + r")\b", re.I)
_RE_PALAVRA = re.compile(r"[\w+#çãõáéíóúâêôà-]+", re.I)
_RE_ALVO = re.compile(r"^(?:" + _ALVOS + r")$", re.I)
_RE_TEXTUAL = re.compile(r"^(?:" + _TEXTUAIS + r")$", re.I)
_RE_NOME_ARQUIVO = re.compile(r"(?<![\w/.-])((?:[\w.-]+/)*[\w.-]+\.(?:" + _EXTENSOES + r"))(?![\w-])", re.I)
_RE_PERGUNTA = re.compile(
    r"(?:^\s*(?:como|o que|qual|quais|por ?que|quando|onde|what|how|why)\b)"
    r"|(?:\bcomo\s+(?:eu\s+)?(?:fa[çc]o|crio|fazer|criar|monto|montar|programo|programar|escrevo|escrever)\b)",
    re.I)
_RE_NEGA = re.compile(
    r"\bn[aã]o\s+(?:\w+\s+){0,2}(?:crie|criar|cria|salv\w+|grav\w+|gere|gerar|escrev\w+|altere|mexa|modifi\w+)\b"
    r"|\bsem\s+(?:\w+\s+){0,2}(?:criar|salvar|gravar|arquivo)\b"
    r"|\b(?:s[oó]|apenas|somente)\s+(?:me\s+)?(?:mostre|mostra|explique|explica|exiba|diga)\b",
    re.I)


def _objeto_e_arquivo(texto: str) -> bool:
    """Depois de um verbo de criação, o que vem é um arquivo/programa (e não um texto comum)?"""
    for m in _RE_VERBO.finditer(texto):
        janela = _RE_PALAVRA.findall(texto[m.end():m.end() + 90])[:7]
        for palavra in janela:
            if _RE_TEXTUAL.match(palavra):
                break               # «faça um resumo do arquivo»: o objeto é um texto
            if _RE_ALVO.match(palavra):
                return True
        if _RE_NOME_ARQUIVO.search(texto[m.end():m.end() + 90]):
            return True             # «corrija o index.html»
    return False


def pede_arquivo(texto: str) -> bool:
    """O pedido é para criar/alterar um arquivo ou programa (e não uma pergunta, explicação ou texto)?"""
    t = str(texto or "").strip()
    if not t or len(t) > 6000:
        return False
    if _RE_NEGA.search(t) or _RE_PERGUNTA.search(t):
        return False
    return _objeto_e_arquivo(t)


# ---------------------------------------------------------------- blocos de código

_RE_BLOCO = re.compile(r"```[ \t]*([\w#+.-]*)[^\n]*\n(.*?)```", re.S)
_RE_DICA_NOME = re.compile(
    r"(?:arquivo|file(?:name)?|nome)\s*[:=]\s*[`\"']?([^\s`\"'>*)]+\.\w{1,6})", re.I)
_PADRAO_POR_LINGUAGEM = {
    "html": "index.html", "htm": "index.html", "css": "style.css", "js": "script.js", "javascript": "script.js",
    "jsx": "App.jsx", "ts": "index.ts", "typescript": "index.ts", "tsx": "App.tsx", "py": "main.py",
    "python": "main.py", "json": "data.json", "md": "README.md", "markdown": "README.md", "txt": "arquivo.txt",
    "text": "arquivo.txt", "java": "Main.java", "kotlin": "Main.kt", "c": "main.c", "cpp": "main.cpp",
    "c++": "main.cpp", "cs": "Program.cs", "csharp": "Program.cs", "rust": "main.rs", "go": "main.go",
    "php": "index.php", "sql": "script.sql", "lua": "main.lua", "yaml": "config.yml", "yml": "config.yml",
    "xml": "data.xml",
}
# Blocos de comandos para o usuário rodar: nunca viram arquivo sem nome explícito.
_SO_COMANDO = {"bash", "sh", "shell", "console", "terminal", "cmd", "powershell", "zsh", "diff"}


def _caminho_seguro(nome: str) -> str:
    nome = str(nome or "").strip().strip("`'\"").replace("\\", "/")
    while nome.startswith("./"):
        nome = nome[2:]
    nome = nome.lstrip("/")
    if not nome or ".." in nome.split("/") or len(nome) > 160 or re.match(r"^[A-Za-z]:", nome):
        return ""
    return nome


def extrair_blocos(resposta: str, pedido: str = "", limite: int = 8) -> list[tuple[str, str]]:
    """[(caminho, conteúdo)] dos blocos de código da resposta que dá para gravar com segurança.

    O nome vem, em ordem: do comentário da primeira linha do bloco («// arquivo: a/b.js»), de uma dica logo antes
    do bloco, do único nome de arquivo citado no pedido, e por fim do padrão da linguagem (html → index.html).
    Blocos de shell sem nome explícito e blocos sem linguagem nem nome são ignorados.
    """
    texto = str(resposta or "")
    nomes_do_pedido = list(dict.fromkeys(m.group(1) for m in _RE_NOME_ARQUIVO.finditer(str(pedido or ""))))
    achados: dict[str, str] = {}
    for m in _RE_BLOCO.finditer(texto):
        linguagem = (m.group(1) or "").strip().lower()
        corpo = m.group(2)
        if not corpo.strip():
            continue
        primeira, _, resto = corpo.partition("\n")
        nome = ""
        dica = _RE_DICA_NOME.search(primeira)
        if dica:
            nome = dica.group(1)
            corpo = resto if resto.strip() else corpo     # o comentário de nome não faz parte do arquivo
        if not nome:
            antes = texto[max(0, m.start() - 200):m.start()]
            ultimo = antes.rsplit("\n", 2)[-1] if "\n" in antes else antes
            ref = _RE_NOME_ARQUIVO.findall(ultimo)
            if ref:
                nome = ref[-1]
        if not nome and len(nomes_do_pedido) == 1 and linguagem not in _SO_COMANDO:
            nome = nomes_do_pedido[0]
        if not nome:
            if linguagem in _SO_COMANDO or not linguagem:
                continue
            nome = _PADRAO_POR_LINGUAGEM.get(linguagem, "")
        nome = _caminho_seguro(nome)
        if not nome:
            continue
        achados[nome] = corpo if corpo.endswith("\n") else corpo + "\n"
        if len(achados) >= limite:
            break
    return list(achados.items())
