def _partes(v):
    return [int(p) for p in str(v).strip().lower().lstrip("v").split(".")]


def mais_nova(a, b):
    pa, pb = _partes(a), _partes(b)
    n = max(len(pa), len(pb))
    pa += [0] * (n - len(pa))
    pb += [0] * (n - len(pb))
    return pa > pb
