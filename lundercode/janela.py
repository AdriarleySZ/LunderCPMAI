"""Janela própria da LunderCode (um aplicativo de verdade, sem abas nem barra de endereço do navegador).

Ordem de tentativa:
 1. pywebview  -> janela nativa (no Windows usa o WebView2 do próprio sistema; vem no Windows 10/11).
 2. Edge/Chrome em modo "aplicativo" (--app) -> também é uma janela sem abas, com perfil só da LunderCode.
 3. Navegador comum (último recurso).
O servidor da LunderCode roda dentro do mesmo programa; fechar a janela encerra a LunderCode (ou só esconde, se ela vive na bandeja).
"""

import os
import shutil
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path

from .config import pasta_dados

TITULO = "LunderCode"
LARGURA, ALTURA = 1366, 850


def _icone() -> str | None:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
    for nome in ("assets/lundercode.ico", "assets/lundercode.png"):
        if (base / nome).is_file():
            return str(base / nome)
    return None


def achar_navegador() -> str | None:
    """Edge ou Chrome (ou Chromium no Linux), para o modo aplicativo."""
    cand = []
    if os.name == "nt":
        for var in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
            raiz = os.environ.get(var)
            if raiz:
                cand += [Path(raiz) / "Microsoft/Edge/Application/msedge.exe", Path(raiz) / "Google/Chrome/Application/chrome.exe"]
    for nome in ("microsoft-edge", "google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome"):
        achado = shutil.which(nome)
        if achado:
            cand.append(Path(achado))
    for c in cand:
        if c.is_file():
            return str(c)
    return None


class Janela:
    def __init__(self, url: str, oculta: bool = False, bandeja: bool = False, forcar_navegador: bool = False):
        self.url, self.oculta, self.bandeja, self.forcar_navegador = url, oculta, bandeja, forcar_navegador
        self.modo: str | None = None          # "janela" | "app" | "navegador"
        self._win = None
        self._proc: subprocess.Popen | None = None
        self._sair = False
        self.fim = threading.Event()

    # ---------- 1. janela nativa ----------
    def _webview(self) -> bool:
        try:
            import webview
        except Exception:
            return False
        try:
            try:
                webview.settings["ALLOW_DOWNLOADS"] = True   # botão "Baixar" dos blocos de código
            except Exception:
                pass
            win = webview.create_window(TITULO, self.url, width=LARGURA, height=ALTURA, min_size=(980, 620),
                                        background_color="#020822", hidden=self.oculta)
            self._win = win

            def fechando():
                if self.bandeja and not self._sair:
                    win.hide()            # vive na bandeja: só esconde
                    return False
                return None

            win.events.closing += fechando
            self.modo = "janela"
            dados = pasta_dados() / "webview"
            dados.mkdir(parents=True, exist_ok=True)
            icone = _icone() if os.name != "nt" else None
            webview.start(private_mode=False, storage_path=str(dados), icon=icone)   # guarda tema e histórico entre aberturas
            return True
        except Exception as e:
            print(f"Janela nativa indisponível ({e}). Tentando o modo aplicativo do navegador.")
            self.modo, self._win = None, None
            return False

    # ---------- 2. Edge/Chrome em modo aplicativo ----------
    def _lancar_app(self, exe: str) -> subprocess.Popen:
        perfil = pasta_dados() / "perfil-janela"
        perfil.mkdir(parents=True, exist_ok=True)
        return subprocess.Popen([exe, f"--app={self.url}", f"--user-data-dir={perfil}", f"--window-size={LARGURA},{ALTURA}",
                                 "--no-first-run", "--no-default-browser-check"])

    def _app_navegador(self) -> bool:
        exe = achar_navegador()
        if not exe:
            return False
        try:
            self.modo = "app"
            if not self.oculta:
                self._proc = self._lancar_app(exe)
            while not self.fim.is_set():
                if self._proc and self._proc.poll() is not None and not self.bandeja:
                    break                 # fechou a janela e a LunderCode não vive na bandeja: acabou
                self.fim.wait(0.5)
            return True
        except Exception as e:
            print(f"Modo aplicativo indisponível ({e}).")
            self.modo = None
            return False

    # ---------- uso ----------
    def executar(self) -> str:
        """Bloqueia até a janela fechar (modos 1 e 2). No modo 3 volta na hora; quem chama espera o sinal `fim`."""
        if not self.forcar_navegador:
            if self._webview():
                return "janela"
            if self._app_navegador():
                return "app"
        if not self.forcar_navegador:
            # A LunderCode é um aplicativo: nunca cai sozinha numa aba de navegador. Explica o que falta.
            self.modo = None
            aviso = ("Não consegui abrir a janela da LunderCode.\n\nInstale o 'WebView2 Runtime' da Microsoft (já vem no Windows 10/11 atualizado) "
                     "e rode iniciar.bat de novo, ou instale o Microsoft Edge/Google Chrome.\n\nSe preferir usar no navegador, abra iniciar-no-navegador.bat.")
            print(aviso)
            if not self.oculta:
                try:
                    import ctypes
                    ctypes.windll.user32.MessageBoxW(0, aviso, "LunderCode", 0x10)
                except Exception:
                    pass
            self.fim.set()
            return "sem-janela"
        self.modo = "navegador"
        if not self.oculta:
            webbrowser.open(self.url)
        return "navegador"

    def mostrar(self) -> None:
        try:
            if self.modo == "janela" and self._win:
                self._win.show()
                try:
                    self._win.restore()
                except Exception:
                    pass
            elif self.modo == "app":
                exe = achar_navegador()
                if exe and not (self._proc and self._proc.poll() is None):
                    self._proc = self._lancar_app(exe)
            else:
                webbrowser.open(self.url)
        except Exception:
            pass

    def sair(self) -> None:
        self._sair = True
        self.fim.set()
        try:
            if self.modo == "janela" and self._win:
                self._win.destroy()
            elif self._proc and self._proc.poll() is None:
                self._proc.terminate()
        except Exception:
            pass
