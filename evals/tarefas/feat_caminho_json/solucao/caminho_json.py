import re

_TOK = re.compile(r"([^.\[\]]+)|\[(-?\d+)\]")


def obter(dados, caminho, padrao=None):
    atual = dados
    for m in _TOK.finditer(caminho or ""):
        chave, idx = m.group(1), m.group(2)
        try:
            atual = atual[int(idx)] if idx is not None else atual[chave]
        except (KeyError, IndexError, TypeError):
            return padrao
    return atual
