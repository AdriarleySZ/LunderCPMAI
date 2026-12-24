#!/usr/bin/env python3
"""Baixa o vídeo do planeta para web/planeta.mp4 (rode uma vez, com internet).
Depois disso o app usa o arquivo local primeiro e não depende mais do link externo."""
import pathlib, sys, urllib.request
URL = "https://d8j0ntlcm91z4.cloudfront.net/user_38xzZboKViGWJOttwIXH07lWA1P/hf_20260912_104036_bd6924f6-3c8e-417e-8465-6d03c8c2e9e6.mp4"
destino = pathlib.Path(__file__).resolve().parent / "web" / "planeta.mp4"
tmp = destino.with_suffix(".part")
try:
    req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as f:
        while True:
            bloco = r.read(1 << 16)
            if not bloco: break
            f.write(bloco)
    tmp.replace(destino)
    print(f"Pronto: {destino} ({destino.stat().st_size/1024/1024:.1f} MB)")
except Exception as e:
    tmp.unlink(missing_ok=True); print("Não consegui baixar:", e); sys.exit(1)
