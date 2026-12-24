"""Terminais de verdade (PTY) para abrir um shell dentro da LunderCode.

Linux/macOS usam o módulo padrão `pty`; o Windows usa o pywinpty (ConPTY). Sem nenhum dos dois, cai num modo
simples por canos (sem tela cheia). A saída fica num buffer circular que vários navegadores podem acompanhar.
"""

import os
import re
from pathlib import Path
import shutil
import subprocess
import threading
import time
import uuid

EH_WINDOWS = os.name == "nt"


class Sessao:
    LIMITE = 512 * 1024

    # aguarda o terminal interativo antes de digitar a mensagem inicial: em vez de um prazo fixo (que
    # digita cedo demais numa máquina lenta, ou perde tempo à toa numa rápida), observa o PTY e só
    # digita quando a saída ficar quieta por um tempinho — sinal de que ela parou de desenhar e está
    # esperando entrada. QUIETO_TUI_S é o tanto de silêncio que basta; LIMITE_TUI_S é o teto (se nunca
    # ficar quieta, digita de qualquer jeito nesse prazo, em vez de nunca digitar).
    QUIETO_TUI_S = 0.45
    LIMITE_TUI_S = 14.0 if EH_WINDOWS else 11.0

    def __init__(self, titulo: str, tipo: str, cwd: str, comando: str | None, cols: int = 120, rows: int = 32,
                 env_extra: dict | None = None, mensagem_inicial: str | None = None):
        self.id = uuid.uuid4().hex[:8]
        self.titulo = titulo
        self.tipo = tipo
        self.comando = comando
        self.cwd = cwd if cwd and os.path.isdir(cwd) else os.path.expanduser("~")
        self.criada = time.time()
        self.modo = ""
        self._env_extra = dict(env_extra or {})
        self._buf = bytearray()
        self._base = 0                      # quantos bytes já saíram do começo do buffer
        self._cv = threading.Condition()
        self._vivo = True
        self._proc = None
        self._mestre = None
        self._iniciar(cols, rows)
        if comando:
            espera = 0.9 if EH_WINDOWS else 0.35
            threading.Timer(espera, lambda: self.escrever(comando + "\r")).start()
            if mensagem_inicial and mensagem_inicial.strip():
                # não abre mais vazio: a tarefa do cargo (ou um briefing genérico) já entra digitada
                # como primeiro prompt, assim que a terminal parecer pronto pra receber texto.
                texto = mensagem_inicial.strip()
                espera_minima = espera + (1.2 if EH_WINDOWS else 0.8)
                threading.Thread(target=self._digitar_quando_pronto, args=(texto, espera_minima), daemon=True).start()

    def _digitar_quando_pronto(self, texto: str, espera_minima: float) -> None:
        time.sleep(espera_minima)           # a TUI nem começou a desenhar ainda logo de cara
        fim = time.time() + self.LIMITE_TUI_S
        pos = self.total
        while self._vivo and time.time() < fim:
            novo, pos, viva = self.ler(pos, timeout=self.QUIETO_TUI_S)
            if not viva:
                return
            if not novo:                    # ficou `QUIETO_TUI_S` sem receber nada: parece pronta
                break
        if self._vivo:
            self.escrever(texto + "\r")

    # ---------- buffer ----------

    def _anexar(self, dados: bytes) -> None:
        with self._cv:
            self._buf.extend(dados)
            if len(self._buf) > self.LIMITE:
                corte = len(self._buf) - self.LIMITE
                del self._buf[:corte]
                self._base += corte
            self._cv.notify_all()

    def _terminou(self) -> None:
        with self._cv:
            self._vivo = False
            self._cv.notify_all()

    @property
    def viva(self) -> bool:
        return self._vivo

    @property
    def total(self) -> int:
        with self._cv:
            return self._base + len(self._buf)

    def ler(self, pos: int, timeout: float = 15.0):
        """Devolve (bytes novos, nova posição, ainda viva?). Espera até `timeout` segundos por algo novo."""
        fim = time.time() + timeout
        with self._cv:
            while True:
                if pos < self._base:
                    pos = self._base
                novo = bytes(self._buf[pos - self._base:])
                if novo or not self._vivo:
                    return novo, pos + len(novo), self._vivo
                restante = fim - time.time()
                if restante <= 0:
                    return b"", pos, self._vivo
                self._cv.wait(restante)

    # ---------- início ----------

    def _iniciar(self, cols: int, rows: int) -> None:
        env = dict(os.environ, TERM="xterm-256color", COLORTERM="truecolor", **self._env_extra)
        if EH_WINDOWS:
            try:
                from winpty import PtyProcess  # pywinpty
                # -ExecutionPolicy Bypass vale só para este terminal da LunderCode (não muda o Windows): sem isso o PowerShell bloqueia
                # scripts (.ps1, como o activate.ps1) com "a execução de scripts foi desabilitada... linha:1 caractere:1"
                shell = ["powershell.exe", "-NoLogo", "-ExecutionPolicy", "Bypass"] if shutil.which("powershell.exe") else ["cmd.exe"]
                self._proc = PtyProcess.spawn(shell, cwd=self.cwd, env=env, dimensions=(rows, cols))
                self.modo = "winpty"
                threading.Thread(target=self._ler_winpty, daemon=True).start()
                return
            except Exception:
                pass
        else:
            try:
                import fcntl
                import pty
                import struct
                import termios
                mestre, escravo = pty.openpty()
                shell = os.environ.get("SHELL") or shutil.which("bash") or "/bin/sh"

                def no_filho():
                    try:
                        fcntl.ioctl(0, termios.TIOCSCTTY, 0)
                    except OSError:
                        pass

                self._proc = subprocess.Popen(
                    [shell], stdin=escravo, stdout=escravo, stderr=escravo, cwd=self.cwd, env=env,
                    start_new_session=True, preexec_fn=no_filho, close_fds=True,
                )
                os.close(escravo)
                self._mestre = mestre
                fcntl.ioctl(mestre, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
                self.modo = "pty"
                threading.Thread(target=self._ler_pty, daemon=True).start()
                return
            except Exception:
                pass
        # reserva: sem terminal de verdade
        shell = (["powershell.exe", "-NoLogo", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", "-"] if EH_WINDOWS and shutil.which("powershell.exe")
                 else [os.environ.get("SHELL") or shutil.which("bash") or "/bin/sh"])
        self._proc = subprocess.Popen(shell, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                      cwd=self.cwd, env=env)
        self.modo = "canos"
        threading.Thread(target=self._ler_canos, daemon=True).start()

    def _ler_pty(self) -> None:
        import select
        fd = self._mestre          # guarda o número: fechar() pode zerar self._mestre enquanto lemos
        try:
            while self._vivo:
                pronto, _, _ = select.select([fd], [], [], 0.5)
                if pronto:
                    dados = os.read(fd, 65536)
                    if not dados:
                        break
                    self._anexar(dados)
                elif self._proc.poll() is not None:
                    break
        except (OSError, ValueError, TypeError):
            pass
        finally:
            self._terminou()

    def _ler_winpty(self) -> None:
        try:
            while True:
                texto = self._proc.read(65536)
                if texto:
                    self._anexar(texto.encode("utf-8", "replace"))
        except Exception:
            pass
        finally:
            self._terminou()

    def _ler_canos(self) -> None:
        try:
            while True:
                dados = self._proc.stdout.read1(4096)
                if not dados:
                    break
                self._anexar(dados)
        except Exception:
            pass
        finally:
            self._terminou()

    # ---------- uso ----------

    def escrever(self, texto: str) -> None:
        if not self._vivo:
            return
        try:
            if self.modo == "pty":
                os.write(self._mestre, texto.encode("utf-8"))
            elif self.modo == "winpty":
                self._proc.write(texto)
            else:
                self._anexar(texto.replace("\r", "\r\n").encode("utf-8"))   # sem terminal, não há eco: faz aqui
                self._proc.stdin.write(texto.replace("\r", "\n").encode("utf-8"))
                self._proc.stdin.flush()
        except Exception:
            pass

    def redimensionar(self, cols: int, rows: int) -> None:
        cols, rows = max(20, min(int(cols), 500)), max(5, min(int(rows), 200))
        try:
            if self.modo == "pty":
                import fcntl
                import struct
                import termios
                fcntl.ioctl(self._mestre, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
            elif self.modo == "winpty":
                self._proc.setwinsize(rows, cols)
        except Exception:
            pass

    def fechar(self) -> None:
        try:
            if self.modo == "winpty":
                self._proc.terminate(force=True)
            elif self._proc is not None:
                if EH_WINDOWS:
                    self._proc.terminate()
                else:
                    import signal
                    try:
                        os.killpg(os.getpgid(self._proc.pid), signal.SIGHUP)
                    except OSError:
                        self._proc.terminate()
        except Exception:
            pass
        self._terminou()           # avisa a thread de leitura para parar antes de fechar o descritor
        if self._mestre is not None:
            time.sleep(0.6)        # a leitura confere a cada 0,5 s
            try:
                os.close(self._mestre)
            except OSError:
                pass
            self._mestre = None
        if self._proc is not None and not isinstance(self.modo, type(None)) and self.modo != "winpty":
            threading.Thread(target=self._colher, daemon=True).start()

    def _colher(self) -> None:
        """Espera o processo acabar (evita deixar processo zumbi)."""
        try:
            self._proc.wait(timeout=5)
        except Exception:
            try:
                self._proc.kill()
                self._proc.wait(timeout=2)
            except Exception:
                pass

    def info(self) -> dict:
        return {"id": self.id, "titulo": self.titulo, "tipo": self.tipo, "viva": self._vivo, "modo": self.modo}


class Terminais:
    def __init__(self, config):
        self._config = config
        self._sessoes: dict[str, Sessao] = {}
        self._trava = threading.Lock()

    def criar(self, tipo: str = "shell", modelo: str | None = None, comando: str | None = None,
              cwd: str | None = None, cols: int = 120, rows: int = 32, titulo: str | None = None,
              mensagem_inicial: str | None = None) -> Sessao:
        cfg = self._config
        titulo_pedido = titulo
        titulo = "Terminal"
        env_extra = None
        if tipo == "opencode":
            raise ValueError("LunderCode Core não é mais uma dependência. Use o LunderCode Core na aba Laboratório.")
        elif tipo == "custom" and comando:
            titulo = comando.split()[0][:24]
        else:
            comando = None
        if titulo_pedido:
            titulo = str(titulo_pedido)[:40]
        # não digita mensagens automaticamente no terminal comum: num shell comum isso seria rodar
        # comando às cegas na cara da pessoa.
        msg_inicial = None
        s = Sessao(titulo, tipo, cwd or cfg["pasta_trabalho"], comando, cols, rows,
                  env_extra=env_extra, mensagem_inicial=msg_inicial)
        with self._trava:
            self._sessoes[s.id] = s
        return s

    def obter(self, sid: str) -> Sessao | None:
        with self._trava:
            return self._sessoes.get(sid)

    def listar(self) -> list[dict]:
        with self._trava:
            return [s.info() for s in self._sessoes.values()]

    def fechar(self, sid: str) -> None:
        with self._trava:
            s = self._sessoes.pop(sid, None)
        if s:
            s.fechar()

    def fechar_todas(self) -> None:
        with self._trava:
            sessoes, self._sessoes = list(self._sessoes.values()), {}
        for s in sessoes:
            s.fechar()


def _garantir_path() -> None:
    """Instaladores como o do uv põem programas em ~/.local/bin: deixa a LunderCode (e seus terminais) enxergá-los já."""
    atual = os.environ.get("PATH", "").split(os.pathsep)
    for d in (Path.home() / ".local" / "bin", Path.home() / ".cargo" / "bin"):
        if d.is_dir() and str(d) not in atual:
            os.environ["PATH"] = os.environ.get("PATH", "") + os.pathsep + str(d)


def diagnostico() -> dict:
    _garantir_path()
    try:
        import winpty  # noqa: F401
        tem_winpty = True
    except Exception:
        tem_winpty = False
    return {
        "so": "windows" if EH_WINDOWS else os.name,
        "git": bool(shutil.which("git")), "uv": bool(shutil.which("uv")), "node": bool(shutil.which("node")),
        "casa": str(Path.home()),
        "winpty": tem_winpty,
        "terminal_completo": (not EH_WINDOWS) or tem_winpty,
    }
