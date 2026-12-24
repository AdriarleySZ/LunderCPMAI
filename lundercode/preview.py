"""Pré-visualização real do projeto, dentro do Laboratório.

Para projeto web sobe o servidor de desenvolvimento de verdade (npm run dev / vite / next / http.server),
escolhe uma porta livre em 127.0.0.1, captura logs, detecta a URL e encerra a árvore de processos ao parar.
Para projetos desktop/jogo não existe incorporação de janela: o estado e os logs aparecem, e a LunderCode
oferece abrir externamente. Nada aqui é animação fingindo ser o aplicativo.
"""

import json
import os
import re
import shutil
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import seguranca

_URL = re.compile(r"https?://(?:localhost|127\.0\.0\.1|\[::1\])(?::(\d{1,5}))?[^\s\"']*")
_MAX_LOG = 400


def _alcancavel(url: str, timeout: float = 0.7) -> bool:
    """Confere se a URL realmente responde HTTP; 401/404 também contam como servidor no ar."""
    if not url:
        return False
    try:
        pedido = urllib.request.Request(url, headers={"User-Agent": "LunderCode-preview"})
        with urllib.request.urlopen(pedido, timeout=max(0.2, float(timeout))) as r:
            return 200 <= int(getattr(r, "status", 200)) < 500
    except urllib.error.HTTPError as e:
        return int(e.code) < 500
    except (urllib.error.URLError, OSError, ValueError):
        return False


def _porta_livre(preferida: int = 0) -> int:
    if preferida:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", int(preferida)))
                return int(preferida)
            except OSError:
                pass
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def detectar(pasta: Path) -> dict:
    """Descobre como rodar o projeto. Devolve {'tipo','rotulo','programa','args','url_padrao','motivo'}."""
    pasta = Path(pasta)
    pkg = pasta / "package.json"
    if pkg.is_file():
        try:
            dados = json.loads(pkg.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            dados = {}
        scripts = dados.get("scripts") if isinstance(dados, dict) else {}
        scripts = scripts if isinstance(scripts, dict) else {}
        roteiro = next((r for r in ("dev", "start", "serve", "preview") if r in scripts), "")
        if roteiro:
            gerenciador = "npm"
            if (pasta / "pnpm-lock.yaml").is_file():
                gerenciador = "pnpm"
            elif (pasta / "yarn.lock").is_file():
                gerenciador = "yarn"
            dependencias = {}
            for chave in ("dependencies", "devDependencies"):
                if isinstance(dados.get(chave), dict):
                    dependencias.update(dados[chave])
            args = ["run", roteiro]
            if "next" in dependencias:
                args += ["--", "-p", "{porta}"]
            elif "vite" in dependencias:
                args += ["--", "--host", "127.0.0.1", "--port", "{porta}"]
            return {"tipo": "node", "rotulo": f"{gerenciador} run {roteiro}",
                    "programa": gerenciador, "args": args, "url_padrao": "http://127.0.0.1:{porta}", "motivo": ""}
        return {"tipo": "node", "rotulo": "projeto Node sem script de execução", "programa": "", "args": [],
                "url_padrao": "", "motivo": "package.json não tem scripts dev/start/serve/preview"}
    if (pasta / "index.html").is_file():
        return {"tipo": "estatico", "rotulo": "página estática", "programa": "python",
                "args": ["-m", "http.server", "{porta}", "--bind", "127.0.0.1", "--directory", "{pasta}"],
                "url_padrao": "http://127.0.0.1:{porta}/", "motivo": ""}
    if (pasta / "manage.py").is_file():
        return {"tipo": "django", "rotulo": "Django", "programa": "python",
                "args": ["manage.py", "runserver", "127.0.0.1:{porta}"],
                "url_padrao": "http://127.0.0.1:{porta}/", "motivo": ""}
    return {"tipo": "desconhecido", "rotulo": "tipo não reconhecido", "programa": "", "args": [],
            "url_padrao": "", "motivo": "não achei package.json, index.html nem manage.py; defina o comando em Ajustes → Laboratório"}


class GerenciadorPreview:
    def __init__(self, cfg, registro=None):
        self.cfg = cfg
        self.registro = registro
        self._trava = threading.Lock()
        self._processo: subprocess.Popen | None = None
        self._logs: list[str] = []
        self._url = ""
        self._porta = 0
        self._tipo = ""
        self._pasta: Path | None = None
        self._inicio = 0.0
        self._estado = "parado"
        self._erro = ""
        self._leitores: list[threading.Thread] = []
        self._vigia: threading.Thread | None = None
        self._parar_vigia = threading.Event()
        self._revisao = 0
        self._assinatura = ""
        self._ultima_alteracao = 0.0

    # ---------- leitura ----------

    def estado(self) -> dict:
        with self._trava:
            processo = self._processo
            vivo = bool(processo and processo.poll() is None)
            if self._estado == "rodando" and not vivo:
                self._estado = "erro" if processo else "parado"
                self._erro = self._erro or "o servidor encerrou"
            elif self._estado == "iniciando" and vivo:
                candidata = self._url or (f"http://127.0.0.1:{self._porta}/" if self._porta else "")
                if candidata and _alcancavel(candidata):
                    self._url = candidata
                    self._estado = "rodando"
                    self._erro = ""
            return {
                "estado": self._estado, "url": self._url, "porta": self._porta, "tipo": self._tipo,
                "pasta": str(self._pasta) if self._pasta else "", "erro": self._erro,
                "logs": list(self._logs[-120:]), "pid": processo.pid if vivo else 0,
                "inicio": self._inicio, "duracao_s": round(time.time() - self._inicio, 1) if self._inicio else 0,
                "revisao": self._revisao, "ultima_alteracao": self._ultima_alteracao,
            }

    def detectar(self, pasta: Path) -> dict:
        return detectar(Path(pasta))

    # ---------- ciclo de vida ----------

    def iniciar(self, pasta: Path, comando: str = "", porta: int = 0) -> dict:
        pasta = Path(pasta).resolve()
        if not pasta.is_dir():
            return {"ok": False, "erro": "a pasta do projeto não existe"}
        with self._trava:
            if self._processo and self._processo.poll() is None:
                return {"ok": False, "erro": "já há uma pré-visualização rodando; pare antes de iniciar outra"}
        det = detectar(pasta)
        programa, args, rotulo = det["programa"], list(det["args"]), det["rotulo"]
        if comando.strip():
            import shlex
            try:
                partes = shlex.split(comando.strip(), posix=(os.name != "nt"))
            except ValueError:
                return {"ok": False, "erro": "comando de pré-visualização inválido"}
            if not partes:
                return {"ok": False, "erro": "comando vazio"}
            programa, args, rotulo = partes[0], partes[1:], comando.strip()
        elif not programa:
            return {"ok": False, "erro": det["motivo"] or "não sei como rodar este projeto"}
        p = _porta_livre(int(porta or self.cfg.get("preview_porta", 0) or 0))
        args = [str(a).replace("{porta}", str(p)).replace("{pasta}", str(pasta)) for a in args]
        ok, motivo = seguranca.comando_permitido(programa, args, str(self.cfg.get("lab_comandos_permitidos", "") or ""))
        if not ok:
            return {"ok": False, "erro": motivo}
        exe = programa if Path(programa).is_file() else (shutil.which(programa) or "")
        if not exe:
            return {"ok": False, "erro": f"não achei {programa} no PATH"}
        env = seguranca.env_limpo({"PORT": str(p), "HOST": "127.0.0.1", "BROWSER": "none"})
        try:
            proc = subprocess.Popen(
                [exe, *args], cwd=str(pasta), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace",
                creationflags=(subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0),
                start_new_session=(os.name != "nt"),
            )
        except (OSError, ValueError) as e:
            return {"ok": False, "erro": f"não consegui iniciar: {e}"}
        with self._trava:
            self._processo = proc
            self._logs = [f"$ {rotulo}"]
            self._url = ""
            self._porta = p
            self._tipo = det["tipo"]
            self._pasta = pasta
            self._inicio = time.time()
            self._estado = "iniciando"
            self._erro = ""
            self._revisao = 0
            self._assinatura = self._assinar(pasta)
            self._parar_vigia.clear()
        leitor = threading.Thread(target=self._ler_saida, args=(proc,), daemon=True, name="preview-log")
        leitor.start()
        self._leitores = [leitor]
        self._vigia = threading.Thread(target=self._vigiar, args=(pasta,), daemon=True, name="preview-vigia")
        self._vigia.start()
        # Espera o servidor responder de verdade. Servidores simples respondem em < 2 s; Vite/Next
        # podem levar mais. Se ainda não respondeu, devolvemos "iniciando" e o estado()
        # promove para "rodando" quando a porta começar a aceitar conexões.
        try:
            espera = max(3.0, min(30.0, float(self.cfg.get("preview_espera_s", 30) or 30)))
        except (TypeError, ValueError):
            espera = 30.0
        limite = time.time() + min(6.0, espera)
        while time.time() < limite:
            if proc.poll() is not None:
                break
            with self._trava:
                candidata = self._url
            if candidata and _alcancavel(candidata):
                with self._trava:
                    self._estado = "rodando"
                    self._erro = ""
                break
            fallback = f"http://127.0.0.1:{p}/"
            if not candidata and _alcancavel(fallback):
                with self._trava:
                    self._url = fallback
                    self._estado = "rodando"
                    self._erro = ""
                break
            time.sleep(0.2)
        with self._trava:
            if proc.poll() is not None:
                self._estado = "erro"
                self._erro = "o processo encerrou ao iniciar; veja os logs"
            elif self._estado != "rodando":
                self._estado = "iniciando"
                self._url = self._url or f"http://127.0.0.1:{p}/"
        if self.registro:
            self.registro.registrar("preview:iniciar", f"{pasta.name} {rotulo} porta {p}")
        return {"ok": True, "url": self._url, "porta": p, "tipo": det["tipo"], "estado": self._estado}

    def _ler_saida(self, proc: subprocess.Popen) -> None:
        try:
            for linha in proc.stdout or []:
                texto = seguranca.redigir(linha.rstrip())
                with self._trava:
                    self._logs.append(texto[:1000])
                    if len(self._logs) > _MAX_LOG:
                        self._logs = self._logs[-_MAX_LOG:]
                    m = _URL.search(texto)
                    if m and not self._url:
                        self._url = m.group(0).rstrip(").,")
        except (OSError, ValueError):
            pass

    def _assinar(self, pasta: Path) -> str:
        """Assinatura barata do workspace: nomes e mtime dos arquivos que importam (sem node_modules/.git)."""
        itens = []
        try:
            for raiz, dirs, arqs in os.walk(pasta):
                dirs[:] = [d for d in dirs if d not in (".git", "node_modules", "__pycache__", ".venv", "dist", "build")]
                for nome in arqs[:200]:
                    try:
                        itens.append(f"{os.path.relpath(os.path.join(raiz, nome), pasta)}:{os.path.getmtime(os.path.join(raiz, nome)):.0f}")
                    except OSError:
                        pass
                if len(itens) > 4000:
                    break
        except OSError:
            pass
        return "|".join(sorted(itens))

    def _vigiar(self, pasta: Path) -> None:
        """Detecta alterações de arquivos e incrementa `revisao` (a página recarrega o iframe)."""
        intervalo = max(1, int(self.cfg.get("preview_atualizar_s", 2) or 2))
        while not self._parar_vigia.wait(intervalo):
            if self._processo is None or self._processo.poll() is not None:
                return
            assinatura = self._assinar(pasta)
            if assinatura != self._assinatura:
                self._assinatura = assinatura
                with self._trava:
                    self._revisao += 1
                    self._ultima_alteracao = time.time()

    def parar(self) -> dict:
        self._parar_vigia.set()
        with self._trava:
            proc = self._processo
            self._processo = None
            self._estado = "parado"
            self._url = ""
        if proc and proc.poll() is None:
            seguranca.matar_arvore(proc)
        if proc:
            try:
                if proc.stdout:
                    proc.stdout.close()
            except (OSError, ValueError):
                pass
        if self.registro:
            self.registro.registrar("preview:parar", str(self._pasta or ""))
        return {"ok": True, "estado": "parado"}

    def reiniciar(self, pasta: Path | None = None, comando: str = "", porta: int = 0) -> dict:
        alvo = Path(pasta) if pasta else self._pasta
        if not alvo:
            return {"ok": False, "erro": "não há projeto para reiniciar"}
        self.parar()
        time.sleep(0.3)
        return self.iniciar(alvo, comando=comando, porta=porta or self._porta)

    def fechar(self) -> None:
        self.parar()
