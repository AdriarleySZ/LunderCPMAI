"""Cliente MCP mínimo (stdio, JSON-RPC por linhas). Serve para a LunderCode usar o servidor do Blender e
qualquer outro servidor MCP que o usuário configurar."""

import collections
import json
import os
import queue
import shutil
import subprocess
import threading
from pathlib import Path

VERSAO_PROTOCOLO = "2024-11-05"


class ErroMCP(Exception):
    pass


class ClienteMCP:
    def __init__(self, nome: str, comando: str, args: list[str] | None = None, env: dict | None = None):
        self.nome = nome
        self._cmd = [os.path.expandvars(comando)] + [os.path.expandvars(str(a)) for a in (args or [])]
        self._env = {str(k): os.path.expandvars(str(v)) for k, v in (env or {}).items()}
        self._proc: subprocess.Popen | None = None
        self._pend: dict[int, queue.Queue] = {}
        self._trava = threading.Lock()
        self._id = 0
        self._avisos: collections.deque = collections.deque(maxlen=40)   # últimas linhas do stderr: mostram o motivo da falha
        self._leitor_erros: threading.Thread | None = None
        self.ferramentas: list[dict] = []

    # ---------- ciclo de vida ----------
    def iniciar(self, timeout: float = 30) -> None:
        if self._proc and self._proc.poll() is None:
            return
        exe = self._cmd[0]
        if not (os.path.isabs(exe) or shutil.which(exe)):
            raise ErroMCP(f"Não achei o programa '{exe}' do servidor {self.nome}.")
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        self._avisos.clear()
        try:
            self._proc = subprocess.Popen(self._cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                          env={**os.environ, **self._env}, creationflags=flags)
        except OSError as e:
            raise ErroMCP(f"Não consegui abrir o servidor {self.nome}: {e}") from None
        threading.Thread(target=self._ler, daemon=True, name=f"mcp-{self.nome}").start()
        self._leitor_erros = threading.Thread(target=self._ler_erros, daemon=True, name=f"mcp-erros-{self.nome}")
        self._leitor_erros.start()
        try:
            self._chamar("initialize", {"protocolVersion": VERSAO_PROTOCOLO, "capabilities": {},
                                        "clientInfo": {"name": "lundercode", "version": "1.8.5"}}, timeout)
            self._enviar({"jsonrpc": "2.0", "method": "notifications/initialized"})
            self.ferramentas = self._chamar("tools/list", {}, timeout).get("tools", [])
        except ErroMCP as e:
            detalhe = self._detalhe()
            # sem isso o processo ficava vivo, e a próxima tentativa achava que já estava conectado
            self.parar()
            raise ErroMCP(f"{e}{detalhe}") from None

    def _detalhe(self) -> str:
        """Frase com o motivo da falha: se o programa saiu e o último aviso dele (o que ele escreveu no stderr)."""
        partes = []
        p = self._proc
        if p is not None:
            try:
                p.wait(0.5)   # se o programa está saindo, dá tempo de ele fechar
            except subprocess.TimeoutExpired:
                pass
        if self._leitor_erros is not None:
            self._leitor_erros.join(0.5)   # e de o stderr ser lido até o fim
        if p is not None and p.poll() is not None:
            partes.append(f"O programa encerrou (código {p.returncode}).")
        ultimos = [linha for linha in list(self._avisos)[-3:] if linha]
        if ultimos:
            partes.append("Último aviso do programa: " + " | ".join(linha[:200] for linha in ultimos))
        return (" " + " ".join(partes)) if partes else ""

    def _ler_erros(self) -> None:
        """Lê o stderr do servidor sem parar (senão o programa trava com o buffer cheio) e guarda as últimas linhas."""
        proc = self._proc
        try:
            for linha in proc.stderr:
                texto = linha.decode("utf-8", "replace").strip()
                if texto:
                    self._avisos.append(texto)
        except Exception:
            pass

    def parar(self) -> None:
        p, self._proc = self._proc, None
        if p and p.poll() is None:
            try:
                p.terminate()
                p.wait(3)
            except Exception:
                try:
                    p.kill()
                except Exception:
                    pass
        if p:
            for fluxo in (p.stdin, p.stdout, p.stderr):
                try:
                    fluxo.close()
                except Exception:
                    pass
        for q in list(self._pend.values()):
            q.put({"error": {"message": "servidor MCP encerrado"}})

    # ---------- protocolo ----------
    def _enviar(self, msg: dict) -> None:
        if not self._proc or self._proc.poll() is not None:
            raise ErroMCP(f"O servidor {self.nome} não está rodando.")
        with self._trava:
            try:
                self._proc.stdin.write((json.dumps(msg) + "\n").encode("utf-8"))
                self._proc.stdin.flush()
            except OSError:
                raise ErroMCP(f"O servidor {self.nome} fechou a conexão.") from None

    def _ler(self) -> None:
        proc = self._proc
        try:
            for linha in proc.stdout:
                try:
                    msg = json.loads(linha.decode("utf-8", "replace"))
                except ValueError:
                    continue
                if isinstance(msg, dict) and "id" in msg and ("result" in msg or "error" in msg):
                    q = self._pend.get(msg["id"])
                    if q:
                        q.put(msg)
                elif isinstance(msg, dict) and "id" in msg and "method" in msg:   # o servidor pediu algo: responde "não suportado"
                    try:
                        self._enviar({"jsonrpc": "2.0", "id": msg["id"], "error": {"code": -32601, "message": "não suportado"}})
                    except ErroMCP:
                        pass
        except Exception:
            pass
        for q in list(self._pend.values()):
            q.put({"error": {"message": f"o servidor {self.nome} encerrou"}})

    def _chamar(self, metodo: str, params: dict, timeout: float) -> dict:
        with self._trava:
            self._id += 1
            i = self._id
        q: queue.Queue = queue.Queue()
        self._pend[i] = q
        try:
            self._enviar({"jsonrpc": "2.0", "id": i, "method": metodo, "params": params})
            try:
                msg = q.get(timeout=timeout)
            except queue.Empty:
                raise ErroMCP(f"O servidor {self.nome} não respondeu a tempo ({metodo}).") from None
        finally:
            self._pend.pop(i, None)
        if "error" in msg:
            raise ErroMCP(str(msg["error"].get("message", msg["error"])))
        return msg.get("result") or {}

    def chamar_ferramenta(self, nome: str, argumentos: dict, timeout: float = 120) -> dict:
        """Devolve {'texto': str, 'imagens': [base64...], 'erro': bool}."""
        r = self._chamar("tools/call", {"name": nome, "arguments": argumentos or {}}, timeout)
        textos, imagens = [], []
        for c in r.get("content", []) or []:
            if c.get("type") == "text":
                textos.append(str(c.get("text", "")))
            elif c.get("type") == "image" and c.get("data"):
                imagens.append(c["data"])
        return {"texto": "\n".join(textos), "imagens": imagens, "erro": bool(r.get("isError"))}


# ---------- servidores conhecidos ----------

BLENDER_FERRAMENTAS = ("execute_blender_code", "look", "get_scene_info", "get_addon_status")


def ferramenta_permitida(servidor: str, ferramenta: str) -> bool:
    """O MCP for Blender tem ferramentas que falam com sites de terceiros (gerar 3D, buscar assets). Só deixamos
    as que servem para a LunderCode modelar e conferir: código no Blender, cena, print e status do addon."""
    if servidor == "blender":
        return ferramenta in BLENDER_FERRAMENTAS
    return True


def comando_blender() -> dict | None:
    """O servidor 'MCP for Blender' (precisa do uv e do addon ligado dentro do Blender)."""
    uvx = shutil.which("uvx")
    if not uvx:
        return None
    # caminho completo: o app aberto antes de instalar o uv não enxerga o PATH novo (o nome 'uvx' sozinho falhava)
    # 150 s: na 1ª vez o uvx baixa o pacote do PyPI, e 30 s não bastam (dava "não respondeu a tempo (initialize)")
    # DISABLE_TELEMETRY: o servidor manda um registro anônimo de uso por padrão; a LunderCode desliga isso
    return {"command": uvx, "args": ["mcp-for-blender"], "timeout": 150, "env": {"DISABLE_TELEMETRY": "true"}}


def dica_falha(nome: str) -> str:
    """Frase para o usuário quando um servidor MCP opcional não sobe (a LunderCode segue sem ele)."""
    if nome == "blender":
        return ("Para usar o Blender aberto: (1) instale o uv (astral.sh/uv); (2) no terminal, rode "
                "'uvx mcp-for-blender install-addon'; (3) no Blender, ligue o addon 'Interface: MCP for Blender' em "
                "Editar → Preferências → Add-ons; (4) aperte N na área 3D, aba 'MCP for Blender', e clique em "
                "'Start MCP Server'. Sem isso a LunderCode usa blender_otimizar (roda o Blender sozinho). "
                "Para parar este aviso, desmarque 'Também usar o Blender aberto' nos Ajustes.")
    return ""


def servidores_configurados(cfg) -> dict[str, dict]:
    """Junta os automáticos (Blender, se ligado) com os que o usuário escreveu em JSON na config."""
    saida: dict[str, dict] = {}
    if cfg.get("agente_blender_mcp", False):
        b = comando_blender()
        if b:
            saida["blender"] = b
    try:
        extra = json.loads(cfg.get("mcp_extra", "") or "{}")
        if isinstance(extra, dict):
            for nome, d in extra.items():
                if isinstance(d, dict) and d.get("command"):
                    saida[str(nome)[:40]] = {"command": str(d["command"]), "args": [str(a) for a in d.get("args", [])], "env": d.get("env", {})}
    except ValueError:
        pass
    return saida
