"""Instala e liga o FreeLLMAPI (https://github.com/tashfeenahmed/freellmapi) sozinha.

Caminho do código-fonte (o do README): git clone → npm install → npm run dev. A API fica em
http://127.0.0.1:3001 (compatível com OpenAI, em /v1). As chaves dos provedores e a chave unificada
ficam no painel do próprio FreeLLMAPI (página Keys); a LunderCode não recebe nem guarda essas chaves.
"""

import os
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

from .config import pasta_dados

REPO = "https://github.com/tashfeenahmed/freellmapi.git"
URL_PADRAO = "http://127.0.0.1:3001/v1"
EH_WINDOWS = os.name == "nt"
_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class ErroFreeLLMInstalar(Exception):
    pass


def pasta() -> Path:
    """Onde o FreeLLMAPI fica: dentro dos dados da LunderCode (não mistura com os seus projetos)."""
    return pasta_dados() / "FreeLLMAPI"


def instalado() -> bool:
    return (pasta() / "package.json").is_file()


def _base(url: str) -> str:
    b = (url or URL_PADRAO).strip().rstrip("/")
    return b if b.endswith("/v1") else b + "/v1"


def no_ar(url: str = URL_PADRAO) -> bool:
    """Qualquer resposta HTTP conta como 'no ar' (até um 401, que só pede a chave)."""
    try:
        urllib.request.urlopen(_base(url) + "/models", timeout=2).close()
        return True
    except urllib.error.HTTPError:
        return True
    except (urllib.error.URLError, OSError, ValueError):
        return False


def faltando() -> list[str]:
    """Programas que precisam ser instalados antes (git e Node.js com npm)."""
    falta = []
    if not shutil.which("git"):
        falta.append("git")
    if not shutil.which("npm"):
        falta.append("node")
    return falta


def _powershell_ou_sh(passos_win: list[str], passos_sh: list[str]) -> str:
    return "; ".join(passos_win) if EH_WINDOWS else " && ".join(passos_sh)


def comando_instalar() -> str:
    """Uma linha para o terminal da LunderCode: instala o que falta, baixa o código, instala as dependências e liga.
    Deixa o servidor rodando no terminal (fechar o terminal desliga o FreeLLMAPI)."""
    d = str(pasta())
    if EH_WINDOWS:
        win = (
            'if (-not (Get-Command git -ErrorAction SilentlyContinue)) { winget install --id Git.Git -e --silent '
            '--accept-package-agreements --accept-source-agreements }',
            'if (-not (Get-Command npm -ErrorAction SilentlyContinue)) { winget install --id OpenJS.NodeJS.LTS -e --silent '
            '--accept-package-agreements --accept-source-agreements; Write-Host "Node.js instalado: feche e abra a LunderCode (ou rode de novo)" }',
            f'if (-not (Test-Path "{d}\\package.json")) {{ git clone {REPO} "{d}" }}',
            f'Set-Location "{d}"',
            "npm install",
            "npm run dev",
        )
        return _powershell_ou_sh(list(win), [])
    sh = (
        "command -v git >/dev/null || { echo 'Instale o git antes.'; exit 1; }",
        "command -v npm >/dev/null || { echo 'Instale o Node.js 20+ antes.'; exit 1; }",
        f'[ -f "{d}/package.json" ] || git clone {REPO} "{d}"',
        f'cd "{d}"',
        "npm install",
        "npm run dev",
    )
    return _powershell_ou_sh([], list(sh))


def comando_iniciar() -> str:
    """Liga um FreeLLMAPI já instalado (no terminal da LunderCode)."""
    d = str(pasta())
    if EH_WINDOWS:
        return _powershell_ou_sh([f'Set-Location "{d}"', "npm run dev"], [])
    return _powershell_ou_sh([], [f'cd "{d}"', "npm run dev"])


def _rodar(cmd: list[str], cwd: Path | None, timeout: int) -> str:
    try:
        r = subprocess.run(cmd, cwd=str(cwd) if cwd else None, capture_output=True, text=True,
                           timeout=timeout, creationflags=_FLAGS)
    except subprocess.TimeoutExpired:
        raise ErroFreeLLMInstalar(f"{cmd[0]} {cmd[1] if len(cmd) > 1 else ''} demorou demais (mais de {timeout // 60} min).") from None
    except OSError as e:
        raise ErroFreeLLMInstalar(f"não consegui rodar {cmd[0]}: {e}") from None
    if r.returncode != 0:
        cauda = " | ".join((r.stderr or r.stdout or "").strip().splitlines()[-4:])
        raise ErroFreeLLMInstalar(f"{cmd[0]} {cmd[1] if len(cmd) > 1 else ''} falhou: {cauda[:500]}")
    return r.stdout


def instalar_e_ligar(log=lambda texto: None, url: str = URL_PADRAO, espera_s: int = 180) -> str:
    """Para o agente: baixa, instala e liga o FreeLLMAPI. Devolve a mensagem final ou levanta ErroFreeLLMInstalar."""
    if no_ar(url):
        return f"O FreeLLMAPI já está no ar em {_base(url)}."
    falta = faltando()
    if falta:
        raise ErroFreeLLMInstalar("faltam programas: " + ", ".join(falta) +
                                  ". Instale com instalar_programa (nome: " + " / ".join(falta) + ") e tente de novo.")
    dest = pasta()
    if not instalado():
        if dest.exists() and any(dest.iterdir()):
            raise ErroFreeLLMInstalar(f"a pasta {dest} já existe e não tem o FreeLLMAPI. Apague essa pasta e tente de novo.")
        dest.parent.mkdir(parents=True, exist_ok=True)
        log("Baixando o FreeLLMAPI do GitHub (git clone)…")
        _rodar(["git", "clone", "--depth", "1", REPO, str(dest)], None, 300)
    npm = shutil.which("npm") or "npm"
    log("Instalando as dependências (npm install)… pode levar vários minutos.")
    _rodar([npm, "install"], dest, 900)
    log("Ligando o FreeLLMAPI (npm run dev)…")
    arquivo_log = open(dest / "freellmapi-lundercode.log", "ab")
    subprocess.Popen([npm, "run", "dev"], cwd=str(dest), stdin=subprocess.DEVNULL, stdout=arquivo_log,
                     stderr=subprocess.STDOUT, creationflags=_FLAGS, start_new_session=not EH_WINDOWS)
    limite = time.time() + espera_s
    while time.time() < limite:
        if no_ar(url):
            return (f"FreeLLMAPI no ar em {_base(url)}. Próximo passo (é com o usuário): abrir http://localhost:3001, "
                    "adicionar as chaves dos provedores na página Keys, copiar a chave unificada e colar em Ajustes → FreeLLMAPI, "
                    "depois clicar em Testar FreeLLMAPI.")
        time.sleep(2)
    raise ErroFreeLLMInstalar(f"instalei, mas o FreeLLMAPI não respondeu em {espera_s} s. Veja o log em {dest / 'freellmapi-lundercode.log'}.")
