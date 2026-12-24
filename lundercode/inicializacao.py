"""Iniciar a LunderCode junto com o computador, evitar abrir duas e esconder a janela preta quando ela vive na bandeja.

Windows: chave "Run" do usuário atual (não precisa de administrador e não mexe em mais nada).
Linux: arquivo em ~/.config/autostart. Outros sistemas: não suportado (a página mostra isso).
"""

import json
import os
import shlex
import socket
import sys
import urllib.request
from pathlib import Path

from .config import pasta_dados

NOME = "LunderCode"
_RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"


def suportado() -> bool:
    return os.name == "nt" or sys.platform.startswith("linux")


def comando(frozen: bool | None = None, exe: str | None = None, python: str | None = None, script: str | None = None) -> str:
    """Linha que o sistema executa no login. Sempre sem abrir o navegador e com o ícone na bandeja."""
    frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    if frozen:   # LunderCode.exe feito pelo PyInstaller
        return f'"{exe or sys.executable}" --sem-navegador --bandeja'
    py = python or sys.executable
    if os.name == "nt" and py.lower().endswith("python.exe"):
        sem_janela = py[:-10] + "pythonw.exe"
        if os.path.exists(sem_janela):
            py = sem_janela
    alvo = script or str(Path(__file__).resolve().parents[1] / "lundercode_app.py")
    return f'"{py}" "{alvo}" --sem-navegador --bandeja'


# ---------- Linux ----------
def _arquivo_linux() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "autostart" / "lundercode.desktop"


def _desktop(cmd: str) -> str:
    partes = shlex.split(cmd)
    return ("[Desktop Entry]\nType=Application\nName=LunderCode\nComment=Assistente pessoal conectada ao LunderCode Core\n"
            f"Exec={' '.join(shlex.quote(p) for p in partes)}\nTerminal=false\nX-GNOME-Autostart-enabled=true\n")


# ---------- API ----------
def ativo() -> bool:
    try:
        if os.name == "nt":
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN, 0, winreg.KEY_READ) as k:
                winreg.QueryValueEx(k, NOME)
            return True
        if sys.platform.startswith("linux"):
            return _arquivo_linux().is_file()
    except (OSError, ImportError):
        pass
    return False


def definir(ligar: bool, cmd: str | None = None) -> bool:
    """Liga ou desliga. Devolve o estado final (True = vai iniciar com o computador)."""
    cmd = cmd or comando()
    try:
        if os.name == "nt":
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN, 0, winreg.KEY_SET_VALUE) as k:
                if ligar:
                    winreg.SetValueEx(k, NOME, 0, winreg.REG_SZ, cmd)
                else:
                    try:
                        winreg.DeleteValue(k, NOME)
                    except FileNotFoundError:
                        pass
        elif sys.platform.startswith("linux"):
            arq = _arquivo_linux()
            if ligar:
                arq.parent.mkdir(parents=True, exist_ok=True)
                arq.write_text(_desktop(cmd), encoding="utf-8")
            else:
                arq.unlink(missing_ok=True)
    except (OSError, ImportError):
        pass
    return ativo()


# ---------- uma LunderCode só ----------
def ja_rodando(timeout: float = 0.6) -> str | None:
    """Se já existe uma LunderCode respondendo, devolve o endereço dela (para só abrir a página); senão, None."""
    try:
        porta = int(json.loads((pasta_dados() / "instancia.json").read_text("utf-8")).get("porta", 0))
    except (OSError, ValueError, TypeError):
        return None
    if not porta:
        return None
    url = f"http://127.0.0.1:{porta}/"
    try:
        with socket.create_connection(("127.0.0.1", porta), timeout=timeout):
            pass
        with urllib.request.urlopen(url, timeout=timeout + 1) as r:
            if r.status == 200 and b"LunderCode" in r.read(4000):
                return url
    except (OSError, ValueError):
        pass
    return None


def esconder_janela_preta() -> None:
    """No Windows, o .exe abre um console; quando a LunderCode vive na bandeja ele só atrapalha."""
    if os.name != "nt":
        return
    try:
        import ctypes
        h = ctypes.windll.kernel32.GetConsoleWindow()
        if h:
            ctypes.windll.user32.ShowWindow(h, 0)
    except Exception:
        pass
