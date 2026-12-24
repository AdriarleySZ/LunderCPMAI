"""Simulação: python -m lundercode.cpm.visao.simular PASTA
Imagens chamadas <tela>__calibrar_*.png calibram; as demais são analisadas."""
import sys
from pathlib import Path

from .base import abrir, ocr
from .telas import Reconhecedor


def simular(pasta, ler=ocr):
    arquivos = sorted(p for p in Path(pasta).iterdir() if p.suffix.lower() in (".png", ".jpg", ".jpeg"))
    r = Reconhecedor()
    for p in arquivos:
        if "__calibrar" in p.name:
            r.calibrar(p.name.split("__")[0], abrir(p.read_bytes()), ler(p.read_bytes()))
    return {p.name: r.reconhecer(abrir(p.read_bytes()), ler(p.read_bytes()))
            for p in arquivos if "__calibrar" not in p.name}


if __name__ == "__main__":
    for nome, res in simular(sys.argv[1]).items():
        print(nome, res["tela"], res["nivel"], res["confianca"])
