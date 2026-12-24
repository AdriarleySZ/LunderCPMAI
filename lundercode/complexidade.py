"""Mede a complexidade de um pedido (trivial a muito complexa) para dimensionar o tamanho da resposta."""

import re
from dataclasses import dataclass

_CODIGO = re.compile(
    r"```|`[^`\n]+`|\b(?:def|class|import|function|const|var|public|private|void|return|print|console\.log)\b"
    r"|=>|->|\{\s*\}|#include|\b(?:bug|stack ?trace|exception|compil\w+|script|api|backend|frontend|"
    r"python|java|kotlin|javascript|typescript|html|css|sql|rust|golang|react|android|c\+\+|c#|powershell|bash)\b",
    re.I,
)
_MATEMATICA = re.compile(
    r"\b(?:calcul\w+|equa[cç][aã]o|integral|derivada|matriz|teorema|prova|probabilidade|somat[oó]rio|"
    r"solve|equation|derivative|theorem)\b|\d\s*[\^*/+\-]\s*\d",
    re.I,
)
_RACIOCINIO = re.compile(
    r"\b(?:explique|analis\w+|compar\w+|por ?que|passo a passo|avalie|vantagens|desvantagens|"
    r"explain|analy[sz]e|compare|why|step[- ]by[- ]step|trade-?offs?)\b",
    re.I,
)
_VARIOS_PASSOS = re.compile(r"\b(?:primeiro|depois|em seguida|al[eé]m disso|por fim)\b|^\s*\d+[.)]\s", re.I | re.M)
_CRIACAO = re.compile(r"\b(?:crie|criar|escreva|gere|gerar|projete|monte|desenvolva|implemente|refatore|corrija|create|write|generate|implement)\b", re.I)

NIVEIS = ["trivial", "simples", "moderada", "complexa", "muito_complexa"]
_TOKENS = {"trivial": 512, "simples": 1024, "moderada": 2048, "complexa": 4096, "muito_complexa": 8192}


@dataclass(frozen=True)
class Complexidade:
    pontos: float
    nivel: str
    max_tokens: int
    codigo: bool


def analisar(texto: str, modo_codigo: bool = False) -> Complexidade:
    n = len(texto)
    pontos = 0.0
    pontos += 0.20 * (0.0 if n < 20 else 0.3 if n < 100 else 0.6 if n < 300 else 0.8 if n < 800 else 1.0)
    tem_codigo = bool(_CODIGO.search(texto))
    tem_mat = bool(_MATEMATICA.search(texto))
    dominio = 1.0 if (tem_codigo and tem_mat) else 0.8 if tem_mat else 0.7 if tem_codigo else 0.0
    pontos += 0.25 * dominio
    pontos += 0.20 * (1.0 if _RACIOCINIO.search(texto) else 0.0)
    pontos += 0.15 * (1.0 if _VARIOS_PASSOS.search(texto) else 0.0)
    pontos += 0.20 * (1.0 if _CRIACAO.search(texto) else 0.0)
    pontos = min(pontos, 1.0)
    nivel = ("trivial" if pontos < 0.12 else "simples" if pontos < 0.28 else "moderada" if pontos < 0.48
             else "complexa" if pontos < 0.68 else "muito_complexa")
    if modo_codigo and NIVEIS.index(nivel) < NIVEIS.index("complexa"):
        nivel = "complexa"  # modo de programação (Laboratório): sempre merece um modelo mais forte e respostas longas
    tokens = _TOKENS[nivel]
    if modo_codigo:
        tokens = max(tokens * 2, 4096)
    return Complexidade(round(pontos, 3), nivel, tokens, tem_codigo or modo_codigo)
