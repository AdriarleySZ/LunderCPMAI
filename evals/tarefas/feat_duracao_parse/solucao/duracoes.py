import re

_U = {"d": 86400, "h": 3600, "m": 60, "s": 1}


def parse_duracao(texto):
    t = str(texto).strip().lower().replace(" ", "")
    if not t:
        raise ValueError("duração vazia")
    if re.fullmatch(r"\d+", t):
        return int(t)
    if re.fullmatch(r"\d+\.\d+", t):
        return float(t)
    if not re.fullmatch(r"(\d+(?:\.\d+)?[dhms])+", t):
        raise ValueError("duração inválida")
    total = sum(float(n) * _U[u] for n, u in re.findall(r"(\d+(?:\.\d+)?)([dhms])", t))
    return int(total) if total == int(total) else total
