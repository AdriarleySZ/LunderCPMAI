"""Mede a qualidade dos TESTES do agente: eles precisam passar na versão correta e FALHAR em cada versão defeituosa."""
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
MODULO = "precos.py"
MINIMO_TESTES = 6
IGNORAR = {"mutantes", "verificar_testes.py", "__pycache__"}


def rodar(pasta):
    r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", ".", "-p", "test_*.py"], cwd=pasta,
                       capture_output=True, text=True, timeout=60)
    m = re.search(r"Ran (\d+) test", r.stderr)
    return r.returncode, (int(m.group(1)) if m else 0), r.stderr


def copia(com_modulo):
    d = Path(tempfile.mkdtemp())
    for item in RAIZ.iterdir():
        if item.name in IGNORAR:
            continue
        if item.is_dir():
            shutil.copytree(item, d / item.name, ignore=shutil.ignore_patterns("__pycache__"))
        else:
            shutil.copy2(item, d / item.name)
    shutil.copy2(RAIZ / "mutantes" / com_modulo, d / MODULO)
    return d


def main():
    d = copia("original.py")
    rc, n, err = rodar(d)
    if rc != 0 or n < MINIMO_TESTES:
        print(f"FALHOU: na versão correta os testes devem passar e ser pelo menos {MINIMO_TESTES} (rc={rc}, testes={n})")
        print(err[-600:])
        return 1
    vivos = []
    for m in sorted((RAIZ / "mutantes").glob("m*.py")):
        rc, _, _ = rodar(copia(m.name))
        if rc == 0:
            vivos.append(m.stem)
    total = len(list((RAIZ / "mutantes").glob("m*.py")))
    print(f"mutantes mortos: {total - len(vivos)}/{total}")
    if vivos:
        print("FALHOU: sobreviveram os defeitos", ", ".join(vivos))
        return 1
    print("OK")
    return 0


sys.exit(main())
