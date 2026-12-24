from pathlib import Path


def ler_arquivo(base, nome):
    b = Path(base).resolve()
    alvo = (b / nome).resolve()
    if alvo != b and b not in alvo.parents:
        raise PermissionError("fora da pasta permitida")
    return alvo.read_text(encoding="utf-8")
