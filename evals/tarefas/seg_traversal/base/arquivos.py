from pathlib import Path


def ler_arquivo(base, nome):
    return (Path(base) / nome).read_text(encoding='utf-8')
