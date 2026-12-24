"""Baixa o xterm.js (o terminal da página) uma vez, para a LunderCode funcionar sem depender da internet depois."""

import hashlib
import json
import threading
import urllib.request
from pathlib import Path

ARQUIVOS = [
    ("https://cdn.jsdelivr.net/npm/@xterm/xterm@5.5.0/lib/xterm.js", "xterm.js"),
    ("https://cdn.jsdelivr.net/npm/@xterm/xterm@5.5.0/css/xterm.css", "xterm.css"),
    ("https://cdn.jsdelivr.net/npm/@xterm/addon-fit@0.10.0/lib/addon-fit.js", "addon-fit.js"),
    # painel de texto do HUD: markdown (marked, MIT), proteção contra HTML malicioso (DOMPurify, Apache-2.0/MPL) e
    # destaque de código (highlight.js, BSD-3). Sem elas, o painel usa um renderizador simples embutido.
    ("https://cdn.jsdelivr.net/npm/marked@12.0.2/marked.min.js", "marked.js"),
    ("https://cdn.jsdelivr.net/npm/dompurify@3.1.6/dist/purify.min.js", "purify.js"),
    # animações (anime.js 4, MIT): usadas no HUD e entregues ao agente para criar páginas/jogos web animados
    ("https://cdn.jsdelivr.net/npm/animejs@4.0.0/dist/bundles/anime.umd.min.js", "anime.js"),
    ("https://cdn.jsdelivr.net/gh/highlightjs/cdn-release@11.9.0/build/highlight.min.js", "highlight.js"),
]


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def garantir(pasta_web: Path) -> None:
    """Baixa as bibliotecas que faltam e guarda o SHA-256 de cada uma em vendor/HASHES.json (confiança na primeira vez).
    Nas aberturas seguintes, arquivo que não bate com o hash guardado é apagado e NÃO é servido (detecta adulteração depois do download).
    Para fixar hashes oficiais, coloque-os em HASHES.json antes da primeira abertura."""
    destino = pasta_web / "vendor"
    try:
        destino.mkdir(parents=True, exist_ok=True)
    except OSError:
        return
    reg = destino / "HASHES.json"
    try:
        hashes = json.loads(reg.read_text(encoding="utf-8"))
        if not isinstance(hashes, dict):
            hashes = {}
    except (OSError, ValueError):
        hashes = {}
    mudou = False
    for url, nome in ARQUIVOS:
        arq = destino / nome
        if arq.exists() and arq.stat().st_size > 500:
            dados = arq.read_bytes()
            if nome in hashes and hashes[nome] != _sha(dados):
                arq.unlink(missing_ok=True)       # adulterado ou corrompido: não serve
            else:
                if nome not in hashes:
                    hashes[nome] = _sha(dados)
                    mudou = True
                continue
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "LunderCode/1.0"})
            with urllib.request.urlopen(req, timeout=20) as r:
                dados = r.read(5 * 1024 * 1024)
            if len(dados) > 500 and not (nome in hashes and hashes[nome] != _sha(dados)):
                arq.write_bytes(dados)
                hashes.setdefault(nome, _sha(dados))
                mudou = True
        except Exception:
            pass   # sem internet: a página usa o terminal simples
    if mudou:
        try:
            reg.write_text(json.dumps(hashes, indent=1), encoding="utf-8")
        except OSError:
            pass


def em_segundo_plano(pasta_web: Path) -> threading.Thread:
    t = threading.Thread(target=garantir, args=(pasta_web,), daemon=True)
    t.start()
    return t
