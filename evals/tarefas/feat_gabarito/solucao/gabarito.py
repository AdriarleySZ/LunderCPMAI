import re


def _obter(dados, caminho):
    atual = dados
    for p in caminho.split("."):
        if isinstance(atual, dict) and p in atual:
            atual = atual[p]
        else:
            raise KeyError(caminho)
    return atual


def renderizar(modelo, dados):
    def sub(m):
        if m.group(0) == "{{":
            return "{"
        if m.group(0) == "}}":
            return "}"
        try:
            return str(_obter(dados, m.group(1)))
        except KeyError:
            return m.group(0)
    return re.sub(r"\{\{|\}\}|\{([A-Za-z_][\w.]*)\}", sub, modelo)
