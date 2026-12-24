"""Gerencia o 9Router local no Android/Termux, sem depender de um PC.

O serviço é iniciado pelo próprio LunderCode One e escuta no endereço local padrão
127.0.0.1:20128. O processo só é encerrado se tiver sido iniciado por esta instância.
"""
from __future__ import annotations

import os
import shutil
import socket
import subprocess
import threading
import time
import urllib.parse
from pathlib import Path


class Gerenciador9Router:
    def __init__(self, pasta_dados: Path, host: str = "127.0.0.1", porta: int = 20128, cfg=None):
        self.pasta_dados = Path(pasta_dados)
        self._host = host
        self._porta = int(porta)
        self._cfg = cfg          # se vier, o endereço é o `router9_url` dos Ajustes (o mesmo que o chat usa)
        self.log_path = self.pasta_dados / "9router.log"
        self._proc: subprocess.Popen | None = None
        self._log = None
        self._lock = threading.RLock()
        self._erro = ""

    def _alvo(self) -> tuple[str, int]:
        """(host, porta) do 9Router: o endereço dos Ajustes quando há config; senão o padrão local.

        Antes o gerenciador olhava sempre 127.0.0.1:20128 enquanto o chat usava `router9_url`: com outra porta, a
        tela dizia «não está respondendo» (e o app tentava abrir um 2º 9Router) mesmo com o serviço aberto.
        """
        if self._cfg is not None:
            try:
                u = urllib.parse.urlparse(str(self._cfg.get("router9_url", "") or ""))
                if u.hostname:
                    return u.hostname, int(u.port or (443 if u.scheme == "https" else 80))
            except (ValueError, TypeError):
                pass
        return self._host, self._porta

    @property
    def host(self) -> str:
        return self._alvo()[0]

    @property
    def porta(self) -> int:
        return self._alvo()[1]

    def _local(self) -> bool:
        return self.host in ("127.0.0.1", "localhost", "::1", "0.0.0.0")

    @staticmethod
    def termux() -> bool:
        return bool(os.environ.get("PREFIX", "").startswith("/data/data/com.termux/files/usr"))

    def _responde(self, timeout: float = 0.35) -> bool:
        try:
            with socket.create_connection((self.host, self.porta), timeout=timeout):
                return True
        except OSError:
            return False

    def estado(self) -> dict:
        with self._lock:
            vivo = bool(self._proc and self._proc.poll() is None)
            responde = self._responde()
            return {
                "instalado": bool(shutil.which("9router")),
                "iniciado_pelo_one": vivo,
                "respondendo": responde,
                "pid": self._proc.pid if vivo else None,
                "url": f"http://{self.host}:{self.porta}",
                "log": str(self.log_path),
                "erro": self._erro,
            }

    def iniciar(self, timeout: float = 18.0) -> dict:
        with self._lock:
            if self._responde():
                self._erro = ""
                return {"ok": True, "texto": "9Router já está respondendo.", **self.estado()}
            if not self._local():
                self._erro = (f"O 9Router configurado ({self.host}:{self.porta}) não está respondendo e não é deste aparelho; "
                              "inicie-o lá ou ajuste o endereço em Ajustes.")
                return {"ok": False, "texto": self._erro, **self.estado()}
            comando = shutil.which("9router")
            if not comando:
                if os.environ.get("LUNDERCODE_ANDROID_APK") == "1":
                    self._erro = "O APK não pode iniciar processos dentro do sandbox do Termux. Abra o Termux e execute `9router`; depois volte ao One."
                else:
                    self._erro = "9Router não instalado. Execute o instalador do LunderCode One no Termux."
                return {"ok": False, "texto": self._erro, **self.estado()}
            if self._proc and self._proc.poll() is not None:
                self._proc = None
            if self._proc is None:
                try:
                    self.pasta_dados.mkdir(parents=True, exist_ok=True)
                    self._log = open(self.log_path, "a", encoding="utf-8", buffering=1)
                    env = dict(os.environ)
                    # O serviço é só para o próprio telefone; não o exponha à rede Wi-Fi.
                    env["HOSTNAME"] = "127.0.0.1"
                    env["PORT"] = str(self.porta)
                    env["NEXT_PUBLIC_BASE_URL"] = f"http://127.0.0.1:{self.porta}"
                    self._proc = subprocess.Popen(
                        [comando], cwd=str(Path.home()), env=env,
                        stdin=subprocess.DEVNULL, stdout=self._log, stderr=subprocess.STDOUT,
                        start_new_session=True, close_fds=True,
                    )
                except OSError as exc:
                    self._erro = f"Não consegui iniciar o 9Router: {exc}"
                    self._proc = None
                    return {"ok": False, "texto": self._erro, **self.estado()}
            fim = time.monotonic() + max(1.0, timeout)
            while time.monotonic() < fim:
                if self._responde():
                    self._erro = ""
                    return {"ok": True, "texto": "9Router iniciado e respondendo localmente.", **self.estado()}
                if self._proc and self._proc.poll() is not None:
                    break
                time.sleep(0.25)
            detalhe = ""
            try:
                detalhe = self.log_path.read_text(encoding="utf-8", errors="replace")[-1800:]
            except OSError:
                pass
            self._erro = "O 9Router não respondeu a tempo. Consulte o log local." + (" " + detalhe[-700:] if detalhe else "")
            return {"ok": False, "texto": self._erro, **self.estado()}

    def parar(self) -> dict:
        with self._lock:
            if not self._proc or self._proc.poll() is not None:
                self._proc = None
                return {"ok": True, "texto": "Não há processo 9Router iniciado pelo One para encerrar.", **self.estado()}
            try:
                self._proc.terminate()
                try:
                    self._proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self._proc.kill()
                    self._proc.wait(timeout=3)
            except OSError as exc:
                self._erro = f"Não consegui encerrar o 9Router: {exc}"
                return {"ok": False, "texto": self._erro, **self.estado()}
            self._proc = None
            if self._log:
                try:
                    self._log.close()
                except OSError:
                    pass
                self._log = None
            return {"ok": True, "texto": "9Router encerrado.", **self.estado()}

    def fechar(self) -> None:
        # O serviço é filho do aplicativo; encerrar o One não deixa processos órfãos.
        self.parar()
