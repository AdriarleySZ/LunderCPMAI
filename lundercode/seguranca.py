"""Registro de segurança (leve, em memória + arquivo rotativo) e auditoria das configurações da LunderCode."""

import collections
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

MAX_MEMORIA = 200
MAX_ARQUIVO = 256 * 1024
JANELA_FALHAS_S = 60
FALHAS_PARA_ATRASO = 10
ATRASO_S = 1.5


class Registro:
    def __init__(self, arquivo: Path | None = None):
        self._trava = threading.Lock()
        self._itens: collections.deque = collections.deque(maxlen=MAX_MEMORIA)
        self._falhas: collections.deque = collections.deque(maxlen=64)
        self.arquivo = arquivo

    def registrar(self, evento: str, detalhe: str = "") -> None:
        agora = time.time()
        detalhe = " ".join(str(detalhe).split())[:200]
        with self._trava:
            self._itens.append({"t": agora, "evento": evento, "detalhe": detalhe})
            if evento.startswith("recusado"):
                self._falhas.append(agora)
            if self.arquivo:
                self._gravar(agora, evento, detalhe)

    def _gravar(self, t: float, evento: str, detalhe: str) -> None:
        try:
            if self.arquivo.exists() and self.arquivo.stat().st_size > MAX_ARQUIVO:
                antigo = self.arquivo.with_suffix(".log.1")
                os.replace(self.arquivo, antigo)
            novo = not self.arquivo.exists()
            with open(self.arquivo, "a", encoding="utf-8") as f:
                f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(t))} {evento} {detalhe}\n")
            if novo:
                try:
                    os.chmod(self.arquivo, 0o600)
                except OSError:
                    pass
        except OSError:
            pass

    def atraso(self) -> float:
        """Pausa curta quando há rajada de pedidos recusados (trava tentativa de adivinhar o token)."""
        corte = time.time() - JANELA_FALHAS_S
        with self._trava:
            n = sum(1 for x in self._falhas if x >= corte)
        return ATRASO_S if n >= FALHAS_PARA_ATRASO else 0.0

    def recentes(self, n: int = 50) -> list[dict]:
        with self._trava:
            return list(self._itens)[-n:][::-1]


def proteger_arquivo(caminho) -> None:
    """Só o próprio usuário lê (no Windows o chmod quase não faz nada, mas não atrapalha)."""
    try:
        if Path(caminho).exists():
            os.chmod(caminho, 0o600)
    except OSError:
        pass


def auditar(cfg, porta: int | None = None, host_servidor: str = "127.0.0.1") -> list[dict]:
    """Confere as configurações e devolve [{ok, titulo, dica}]."""
    r: list[dict] = []

    def ver(ok: bool, titulo: str, dica: str = "") -> None:
        r.append({"ok": bool(ok), "titulo": titulo, "dica": "" if ok else dica})

    ver(host_servidor in ("127.0.0.1", "localhost", "::1"), "Servidor só aceita conexões deste computador (127.0.0.1)",
        "O servidor está exposto na rede. Reinicie a LunderCode com o endereço padrão.")
    ver(True, "Brain local: a memória do projeto fica neste computador",
        "A memória é guardada em SQLite na pasta de dados da LunderCode e só entra no prompt quando é relevante.")
    ver(cfg["virustotal_exigir"], "Downloads e instalações passam pelo VirusTotal", "Desligado: arquivos baixados não são conferidos.")
    if str(cfg["gemini_chave"]).strip():
        ver(False, "Gemini ligado: o que você manda para ele sai do computador",
            "No plano grátis o Google pode usar o que você envia para melhorar os produtos dele. Não envie senhas nem dados pessoais.")
    segredos = [k for k in ("virustotal_chave", "gemini_chave", "opencode_senha", "router9_chave", "voz_clone_chave", "tts_chave")
                if str(cfg.get(k, "") if hasattr(cfg, "get") else cfg[k]).strip()]
    if segredos:
        ver(True, f"{len(segredos)} chave(s) guardada(s) só na sua conta do sistema (config.json, permissão restrita)")
    return r


# ---------------------------------------------------------------------------
# Política de execução do Laboratório: caminhos, comandos, segredos e saída.
# ---------------------------------------------------------------------------

# Programas que o Laboratório pode executar sem pedir confirmação. Nada de shell: a lista é de executáveis.
PROGRAMAS_PADRAO = {
    "python", "python3", "py", "node", "npm", "npx", "pnpm", "yarn", "pytest", "git",
    "dotnet", "cargo", "rustc", "go", "java", "javac", "mvn", "gradle", "gradlew",
    "make", "cmake", "ninja", "tsc", "vitest", "jest", "ruff", "mypy", "uv", "deno", "bun",
}

# Nunca executados pelo Laboratório, nem se o usuário pedir: não são necessários para compilar/testar.
PROGRAMAS_PROIBIDOS = {
    "cmd", "cmd.exe", "powershell", "powershell.exe", "pwsh", "bash", "sh", "zsh",
    "curl", "wget", "reg", "regedit", "sc", "bcdedit", "diskpart", "format", "del",
    "rm", "rmdir", "shutdown", "cipher", "takeown", "icacls", "netsh", "schtasks",
}

_METACARACTERES = re.compile(r"[\x00\r\n]")

_PADROES_SEGREDO = [
    re.compile(r"\b(sk|rk|pk)-[A-Za-z0-9_-]{16,}"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{20,}"),
    re.compile(r"\b(ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}"),
    re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]{12,}"),
    re.compile(r"(?i)((?:api[_-]?key|token|senha|password|secret|chave)\s*[:=]\s*)['\"]?[^\s'\"]{8,}"),
    re.compile(r"(?i)\b(token|senha|password|secret)\s+[A-Za-z0-9._~+/=-]{8,}"),
]


def segredos_config(cfg) -> list[str]:
    """Lista apenas valores secretos configurados para redigir saídas e eventos sem os expor."""
    try:
        from .config import SEGREDOS
        return [str(cfg.get(chave, "") or "") for chave in SEGREDOS if len(str(cfg.get(chave, "") or "")) >= 4]
    except Exception:
        return []


def redigir(texto, segredos=()) -> str:
    """Remove credenciais de logs, erros e diffs. Conservador: na dúvida, apaga."""
    s = str(texto)
    for valor in segredos:
        v = str(valor or "")
        if len(v) >= 4:
            s = s.replace(v, "********")
    for padrao in _PADROES_SEGREDO:
        if padrao.groups:
            s = padrao.sub(lambda m: (m.group(1) or "") + "********", s)
        else:
            s = padrao.sub("********", s)
    return s


def dentro_de(base: Path, alvo) -> Path | None:
    """Devolve o caminho resolvido se ele estiver dentro de `base`; senão None (sem escapar por .. ou link)."""
    try:
        b = Path(base).resolve()
        a = Path(alvo)
        a = (a if a.is_absolute() else b / a).resolve()
    except (OSError, ValueError):
        return None
    if a == b:
        return a
    return a if b in a.parents else None


def comando_permitido(programa: str, args: list[str], extras: str = "") -> tuple[bool, str]:
    """Valida programa e argumentos. Devolve (ok, motivo). Sem shell: não há concatenação de comandos."""
    nome = Path(str(programa)).name.lower()
    if not nome or _METACARACTERES.search(nome):
        return False, "programa inválido"
    if nome in PROGRAMAS_PROIBIDOS:
        return False, f"{nome} não é permitido pelo Laboratório"
    permitidos = set(PROGRAMAS_PADRAO)
    permitidos.update(x.strip().lower() for x in str(extras or "").replace(",", "\n").splitlines() if x.strip())
    if nome not in permitidos:
        return False, f"{nome} não está na lista de programas permitidos (Ajustes → Laboratório)"
    if not isinstance(args, (list, tuple)) or len(args) > 64:
        return False, "argumentos inválidos"
    for a in args:
        if not isinstance(a, str) or _METACARACTERES.search(a) or len(a) > 4096:
            return False, "argumento inválido"
    return True, ""


def _env_sem_segredos(extra: dict | None = None) -> dict:
    env = {}
    for k, v in os.environ.items():
        if k.upper().startswith(("OPENCODE_SERVER_", "LUNDERCODE_", "GEMINI_", "OPENAI_", "ANTHROPIC_")):
            continue
        env[k] = v
    env["PYTHONIOENCODING"] = "utf-8"
    env["NO_COLOR"] = "1"
    env.update({str(k): str(v) for k, v in (extra or {}).items()})
    return env


def executar_seguro(programa: str, args: list[str], cwd: Path, timeout: float = 120,
                    limite_saida: int = 65536, extras: str = "", env_extra: dict | None = None,
                    segredos=()) -> dict:
    """Executa um programa da lista permitida, sem shell, com timeout, saída limitada e segredos redigidos.

    Devolve {'ok', 'codigo', 'saida', 'erro', 'truncado', 'tempo'} — erro como valor, nunca exceção.
    """
    inicio = time.time()
    ok, motivo = comando_permitido(programa, args, extras)
    if not ok:
        return {"ok": False, "codigo": None, "saida": "", "erro": motivo, "truncado": False, "tempo": 0.0}
    exe = programa
    if not Path(exe).is_file():
        exe = shutil.which(programa) or shutil.which(programa + ".cmd") or shutil.which(programa + ".exe") or ""
    if not exe:
        return {"ok": False, "codigo": None, "saida": "", "erro": f"não achei {programa} no PATH", "truncado": False, "tempo": 0.0}
    try:
        processo = subprocess.Popen(
            [exe, *args], cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL, env=_env_sem_segredos(env_extra), text=True,
            encoding="utf-8", errors="replace",
            creationflags=(subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0),
            start_new_session=(os.name != "nt"),
        )
    except (OSError, ValueError) as e:
        return {"ok": False, "codigo": None, "saida": "", "erro": redigir(str(e), segredos), "truncado": False, "tempo": 0.0}
    try:
        saida, _ = processo.communicate(timeout=max(1.0, float(timeout)))
        codigo = processo.returncode
        estourou = False
    except subprocess.TimeoutExpired:
        estourou = True
        codigo = None
        saida = ""
        matar_arvore(processo)
        try:
            saida, _ = processo.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            processo.kill()
    truncado = len(saida or "") > limite_saida
    texto = redigir((saida or "")[:limite_saida], segredos)
    return {"ok": (codigo == 0 and not estourou), "codigo": codigo, "saida": texto,
            "erro": "tempo esgotado" if estourou else ("" if codigo == 0 else f"saiu com código {codigo}"),
            "truncado": truncado, "tempo": round(time.time() - inicio, 2)}


def matar_arvore(processo: subprocess.Popen) -> None:
    """Fecha o processo e os filhos (o servidor de pré-visualização não pode virar órfão)."""
    if processo.poll() is not None:
        return
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(processo.pid), "/T", "/F"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10,
                           creationflags=subprocess.CREATE_NO_WINDOW)
        else:
            import signal
            os.killpg(os.getpgid(processo.pid), signal.SIGTERM)
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        processo.wait(timeout=5)
    except subprocess.TimeoutExpired:
        try:
            processo.kill()
        except OSError:
            pass


def auditar_laboratorio(cfg) -> list[dict]:
    """Itens de segurança específicos da aba Laboratório."""
    r: list[dict] = []

    def ver(ok: bool, titulo: str, dica: str = "") -> None:
        r.append({"ok": bool(ok), "titulo": titulo, "dica": "" if ok else dica})

    url = str(cfg.get("router9_url", "http://127.0.0.1:20128/v1") or "").lower() if hasattr(cfg, "get") else ""
    ver(url.startswith(("http://127.0.0.1", "http://localhost", "http://[::1]")),
        "9Router aponta para este dispositivo", "O endereço não é local; confirme que deseja enviar prompts ao servidor remoto.")
    ver(bool(str(cfg.get("router9_chave", "") or "").strip()),
        "Chave de API do 9Router configurada", "Cole a chave de API do 9Router em Ajustes.")
    ver(int(cfg.get("lab_max_agentes", 3)) <= 6, "Poucos agentes simultâneos",
        "Muitos agentes ao mesmo tempo gastam CPU e aumentam o risco de conflito nos arquivos.")
    ver(bool(str(cfg.get("lab_pasta", "")).strip()), "Workspace do Laboratório definido",
        "Sem workspace, a LunderCode usa a pasta de trabalho e pede confirmação para qualquer outra pasta.")
    return r


def env_limpo(extra=None):
    """Ambiente para processos do Laboratorio, sem variaveis que carregam credenciais."""
    return _env_sem_segredos(extra)
