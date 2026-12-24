"""Gera lundercode-interface-teste.html: a interface inteira num arquivo só, com um servidor de mentira (abre com dois cliques).

Funciona em Windows, Linux e macOS: tudo (estilos, scripts e bibliotecas de `web/`) é embutido no HTML.
"""
import json
import re
from pathlib import Path

w = Path(__file__).parent / "web"
ler = lambda n: (w / n).read_text("utf-8")
escapar = lambda s: s.replace("</script", "<\\/script")

pagina = ler("index.html").replace("__TOKEN__", "teste")


def css(m):
    caminho = m.group(1).lstrip("/")
    try:
        return "<style>" + ler(caminho) + "</style>"
    except OSError:
        return m.group(0)


def js(m):
    caminho = m.group(1).lstrip("/")
    try:
        codigo = ler(caminho)
    except OSError:
        return m.group(0)
    if caminho == "util.js":
        codigo = ler("mock.js") + "\n" + codigo
    return "<script>" + escapar(codigo) + "</script>"


pagina = re.sub(r'<link rel="stylesheet" href="(/(?!https?:)[^"]+)">', css, pagina)
pagina = re.sub(r'<script src="(/(?!https?:)[^"]+)"></script>', js, pagina)

Path(__file__).with_name("lundercode-interface-teste.html").write_text(pagina, "utf-8")
print("ok", len(pagina) // 1024, "KB")
