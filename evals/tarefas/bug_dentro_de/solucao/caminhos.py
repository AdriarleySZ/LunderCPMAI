from pathlib import Path


def dentro_de(base, alvo):
    b = Path(base).resolve()
    a = Path(alvo)
    a = (a if a.is_absolute() else b / a).resolve()
    return a == b or b in a.parents
