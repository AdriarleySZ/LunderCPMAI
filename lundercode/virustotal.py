"""VirusTotal: confere o hash (SHA-256) de tudo que a LunderCode baixa ou instala, antes de usar.
Chave grátis em virustotal.com (limite: 4 consultas/minuto, 500/dia). Só consulta o hash; só envia o arquivo se o usuário permitir nos Ajustes."""

import hashlib
import json
import threading
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

HOST = "www.virustotal.com"
LIMITE_ENVIO = 32 * 1024 * 1024        # acima disso o VirusTotal exige outro tipo de envio: não enviamos
EXTENSOES_RISCO = {".jar", ".exe", ".msi", ".dll", ".bat", ".cmd", ".ps1", ".sh", ".zip", ".vbs", ".js", ".msix", ".appx", ".7z", ".rar"}


class ErroVT(Exception):
    pass


class _SemRedirecionar(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def sha256_arquivo(caminho: Path) -> str:
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(1024 * 1024), b""):
            h.update(bloco)
    return h.hexdigest()


def _requisitar(metodo: str, caminho_api: str, chave: str, corpo: bytes | None = None, tipo: str = "") -> tuple[int, bytes]:
    req = urllib.request.Request(f"https://{HOST}/api/v3{caminho_api}", data=corpo, method=metodo,
                                 headers={"x-apikey": chave, "accept": "application/json", "User-Agent": "LunderCode"})
    if tipo:
        req.add_header("Content-Type", tipo)
    try:
        with urllib.request.build_opener(_SemRedirecionar).open(req, timeout=60) as r:
            return r.status, r.read(2_000_000)
    except urllib.error.HTTPError as e:
        return e.code, e.read(200_000) if hasattr(e, "read") else b""
    except (urllib.error.URLError, OSError, TimeoutError) as e:
        raise ErroVT(f"sem acesso ao VirusTotal: {e}")


class Limitador:
    """Respeita o limite do plano grátis (por padrão 1 consulta a cada 16 s)."""
    def __init__(self, intervalo_s: float = 16.0):
        self.intervalo, self._ultimo, self._trava = intervalo_s, 0.0, threading.Lock()

    def esperar(self, parar=lambda: False) -> None:
        with self._trava:
            while not parar():
                falta = self._ultimo + self.intervalo - time.time()
                if falta <= 0:
                    break
                time.sleep(min(falta, 0.5))
            self._ultimo = time.time()


LIMITADOR = Limitador()


def _resumo(attrs: dict, sha: str) -> dict:
    s = attrs.get("last_analysis_stats") or attrs.get("stats") or {}
    mal, sus = int(s.get("malicious", 0)), int(s.get("suspicious", 0))
    total = mal + sus + int(s.get("harmless", 0)) + int(s.get("undetected", 0))
    return {"estado": "desconhecido" if total == 0 else ("malicioso" if mal else ("suspeito" if sus else "limpo")),
            "malicioso": mal, "suspeito": sus, "total": total, "sha256": sha, "link": f"https://www.virustotal.com/gui/file/{sha}"}


def consultar(sha: str, chave: str, parar=lambda: False) -> dict:
    if len(sha) != 64 or not all(c in "0123456789abcdef" for c in sha.lower()):
        raise ErroVT("hash inválido")
    for tentativa in range(3):
        LIMITADOR.esperar(parar)
        st, corpo = _requisitar("GET", f"/files/{sha.lower()}", chave)
        if st == 404:
            return {"estado": "desconhecido", "malicioso": 0, "suspeito": 0, "total": 0, "sha256": sha, "link": f"https://www.virustotal.com/gui/file/{sha}"}
        if st == 429:
            time.sleep(0 if parar() else 30)
            continue
        if st in (401, 403):
            raise ErroVT("a chave do VirusTotal foi recusada (confira nos Ajustes)")
        if st != 200:
            raise ErroVT(f"o VirusTotal respondeu {st}")
        try:
            return _resumo(json.loads(corpo.decode("utf-8", "replace"))["data"]["attributes"], sha)
        except (ValueError, KeyError, TypeError):
            raise ErroVT("resposta inesperada do VirusTotal")
    raise ErroVT("limite de consultas do VirusTotal atingido; tente mais tarde")


def enviar(caminho: Path, chave: str, parar=lambda: False, espera_s: int = 150) -> dict:
    """Envia o arquivo (público no VirusTotal!) e espera a análise."""
    if caminho.stat().st_size > LIMITE_ENVIO:
        raise ErroVT("arquivo maior que 32 MB: não envio")
    lim = uuid.uuid4().hex
    corpo = (f"--{lim}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{caminho.name.replace(chr(34), '_')}\"\r\n"
             "Content-Type: application/octet-stream\r\n\r\n").encode() + caminho.read_bytes() + f"\r\n--{lim}--\r\n".encode()
    LIMITADOR.esperar(parar)
    st, resp = _requisitar("POST", "/files", chave, corpo, f"multipart/form-data; boundary={lim}")
    if st != 200:
        raise ErroVT(f"não consegui enviar o arquivo (resposta {st})")
    try:
        id_ = json.loads(resp.decode())["data"]["id"]
    except (ValueError, KeyError, TypeError):
        raise ErroVT("resposta inesperada ao enviar")
    sha = sha256_arquivo(caminho)
    fim = time.time() + espera_s
    while time.time() < fim and not parar():
        LIMITADOR.esperar(parar)
        st, r = _requisitar("GET", f"/analyses/{id_}", chave)
        if st == 200:
            a = json.loads(r.decode())["data"]["attributes"]
            if a.get("status") == "completed":
                return _resumo(a, sha)
        time.sleep(5)
    raise ErroVT("a análise do VirusTotal demorou demais")


def verificar_arquivo(caminho: Path, chave: str, enviar_se_novo: bool = False, parar=lambda: False) -> dict:
    sha = sha256_arquivo(caminho)
    r = consultar(sha, chave, parar)
    if r["estado"] == "desconhecido" and enviar_se_novo:
        r = enviar(caminho, chave, parar)
    return r


def frase(r: dict) -> str:
    base = {"limpo": f"VirusTotal: limpo ({r['total']} antivírus, 0 detecções)",
            "suspeito": f"VirusTotal: SUSPEITO ({r['suspeito']} suspeitos de {r['total']})",
            "malicioso": f"VirusTotal: MALICIOSO ({r['malicioso']} detecções de {r['total']})",
            "desconhecido": "VirusTotal: arquivo nunca analisado (sem veredito)"}[r["estado"]]
    return f"{base} {r['link']}"
