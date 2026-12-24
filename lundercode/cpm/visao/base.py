"""Imagem, confiança e OCR."""
import base64
import io
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

ALTA, MEDIA = 0.85, 0.6
MAX_BYTES = 12 * 1024 * 1024
LADO_MAX = 1600


def nivel(c):
    return "alta" if c >= ALTA else "media" if c >= MEDIA else "baixa"


def decisao(c):
    return {"alta": "continuar", "media": "nova_captura", "baixa": "pedir_ajuda"}[nivel(c)]


def selo(dados, c):
    c = round(max(0.0, min(1.0, float(c))), 2)
    return {**dados, "confianca": c, "nivel": nivel(c), "decisao": decisao(c)}


def abrir(dados: bytes):
    from PIL import Image
    if not dados or len(dados) > MAX_BYTES:
        raise ValueError("Imagem vazia ou grande demais.")
    try:
        img = Image.open(io.BytesIO(dados))
        if img.width * img.height > 20_000_000:
            raise ValueError("Imagem com resolução grande demais.")
        img = img.convert("RGB")
    except (OSError, Image.DecompressionBombError):
        raise ValueError("Arquivo de imagem inválido.") from None
    img.thumbnail((LADO_MAX, LADO_MAX))
    return img


def jpg(img) -> bytes:
    b = io.BytesIO()
    img.save(b, "JPEG", quality=92)
    return b.getvalue()


def b64(img) -> str:
    return base64.b64encode(jpg(img)).decode()


def recortar(img, caixa):
    x1, y1, x2, y2 = caixa
    if not (0 <= x1 < x2 <= 1 and 0 <= y1 < y2 <= 1):
        raise ValueError("Recorte inválido.")
    return img.crop((int(x1 * img.width), int(y1 * img.height), int(x2 * img.width), int(y2 * img.height)))


def cores(img, n=5):
    p = img.resize((128, 128)).quantize(n)
    paleta = p.getpalette()
    return [{"cor": "#%02X%02X%02X" % tuple(paleta[i * 3:i * 3 + 3]), "fracao": round(q / 16384, 3)}
            for q, i in sorted(p.getcolors(), reverse=True)]


def ocr_tesseract(dados: bytes):
    """Só para simulação e testes no PC."""
    if not shutil.which("tesseract"):
        raise ValueError("OCR indisponível (instale o tesseract).")
    img = abrir(dados)
    with tempfile.TemporaryDirectory() as d:
        arq = Path(d) / "q.png"
        img.save(arq)
        saida = subprocess.run(["tesseract", str(arq), "-", "--psm", "11", "tsv"], capture_output=True,
                               text=True, timeout=30).stdout
    linhas = []
    for l in saida.splitlines()[1:]:
        c = l.split("\t")
        if len(c) == 12 and c[11].strip() and float(c[10]) >= 40:
            x, y, w, h = map(int, c[6:10])
            linhas.append({"texto": c[11], "caixa": [x / img.width, y / img.height,
                                                     (x + w) / img.width, (y + h) / img.height]})
    return linhas


def ocr(dados: bytes, driver=None):
    falha = None
    if driver is not None:
        try:
            return json.loads(driver.ocr(dados))
        except Exception as e:   # fora do APK ou falha do ML Kit: tenta o OCR do PC
            falha = e
    try:
        return ocr_tesseract(dados)
    except ValueError:
        if falha is None or not shutil.which("tesseract"):
            return []   # sem OCR, os ícones e amostras ainda funcionam
        raise
