"""Avisa quando existe uma versão nova da LunderCode (olha a última "release" do repositório no GitHub). Nunca instala sozinha."""

import json
import re
import time
import urllib.error
import urllib.request

_REPO = re.compile(r"^[A-Za-z0-9_.-]{1,60}/[A-Za-z0-9_.-]{1,100}$")
_cache: dict[str, tuple[float, dict]] = {}
VALIDADE = 6 * 3600


def versao_tupla(v: str) -> tuple[int, ...]:
    nums = re.findall(r"\d+", str(v).split("-")[0])
    return tuple(int(n) for n in nums[:4]) or (0,)


def mais_nova(ultima: str, atual: str) -> bool:
    a, b = versao_tupla(ultima), versao_tupla(atual)
    n = max(len(a), len(b))
    return a + (0,) * (n - len(a)) > b + (0,) * (n - len(b))


def verificar(repo: str, atual: str, forcar: bool = False, abrir=None) -> dict:
    repo = (repo or "").strip().strip("/")
    base = {"configurado": bool(repo), "atual": atual, "ultima": "", "nova": False, "url": "", "arquivo": ""}
    if not repo:
        return base
    if not _REPO.match(repo):
        return dict(base, erro="Use o formato usuario/repositorio (ex.: joao/LunderCode).")
    agora = time.time()
    if not forcar and repo in _cache and agora - _cache[repo][0] < VALIDADE:
        return dict(_cache[repo][1], atual=atual, nova=mais_nova(_cache[repo][1].get("ultima", ""), atual))
    abrir = abrir or urllib.request.urlopen
    req = urllib.request.Request(f"https://api.github.com/repos/{repo}/releases/latest",
                                 headers={"User-Agent": "LunderCode", "Accept": "application/vnd.github+json"})
    try:
        with abrir(req, timeout=6) as r:
            dados = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return dict(base, erro="Ainda não há nenhuma versão publicada nesse repositório." if e.code == 404 else f"O GitHub respondeu erro {e.code}.")
    except (urllib.error.URLError, OSError, ValueError, TimeoutError):
        return dict(base, erro="Não consegui falar com o GitHub (sem internet?).")
    ultima = str(dados.get("tag_name") or dados.get("name") or "")
    arquivo = next((a.get("browser_download_url", "") for a in dados.get("assets", []) if str(a.get("name", "")).lower().endswith(".exe")), "")
    url = str(dados.get("html_url") or "")
    if not url.startswith("https://github.com/"):
        url = f"https://github.com/{repo}/releases"
    res = dict(base, ultima=ultima, url=url, arquivo=arquivo if arquivo.startswith("https://") else "", nova=mais_nova(ultima, atual))
    _cache[repo] = (agora, res)
    return res
