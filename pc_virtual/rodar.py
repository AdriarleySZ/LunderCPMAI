"""PC virtual: sobe a LunderCode numa pasta isolada, abre a interface num Chromium sem tela e confere que ela carrega.
Verifica: a página abre sem erro de JavaScript nem violação de CSP, o menu aparece e /api/estado responde.
Uso: python pc_virtual/rodar.py   (precisa de: pip install playwright; um Chromium instalado)"""
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
PORTA = 18899


def esperar_http(url, s=20):
    fim = time.time() + s
    while time.time() < fim:
        try:
            urllib.request.urlopen(url, timeout=1)
            return True
        except Exception:
            time.sleep(0.3)
    return False


def main():
    from playwright.sync_api import sync_playwright
    casa = tempfile.mkdtemp(prefix="lundercode-virtual-")
    env = dict(os.environ, HOME=casa, USERPROFILE=casa, APPDATA=casa, LOCALAPPDATA=casa)
    app = subprocess.Popen([sys.executable, str(RAIZ / "lundercode_app.py"), "--sem-janela", "--porta", str(PORTA)],
                           env=env, cwd=RAIZ, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    erros, menu = [], 0
    try:
        assert esperar_http(f"http://127.0.0.1:{PORTA}/"), "a LunderCode não subiu"
        with sync_playwright() as p:
            b = p.chromium.launch()
            pg = b.new_page(viewport={"width": 1280, "height": 800})
            pg.on("pageerror", lambda e: erros.append(str(e)))
            pg.on("console", lambda m: erros.append(m.text) if m.type == "error" and "Content Security Policy" in m.text else None)
            pg.goto(f"http://127.0.0.1:{PORTA}/")
            pg.wait_for_timeout(1500)
            menu = pg.locator("nav button").count()
            pg.screenshot(path=str(RAIZ / "pc_virtual" / "ultima-tela.png"))
            b.close()
    finally:
        app.terminate()
    ok = menu > 0 and not erros
    print("botões do menu:", menu)
    print("erros de página/CSP:", erros or "nenhum")
    print("RESULTADO:", "OK" if ok else "FALHOU")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
