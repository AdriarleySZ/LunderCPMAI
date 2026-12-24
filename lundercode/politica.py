"""Humano no ponto certo: aprova sozinho só o que é comprovadamente seguro; pergunta no irreversível.

Três saídas: "permitir" (rotina segura dentro do workspace), "negar" (catastrófico) e "humano" (qualquer
dúvida). É uma LISTA DE PERMISSÕES estrita — o que não está nela vai para a pessoa. Comandos com
encadeamento, redirecionamento ou substituição de shell nunca são aprovados automaticamente.
Classes de risco que sempre exigem o humano: irreversivel, instalacao, rede, execucao, fora_do_workspace, sensivel.
"""
from __future__ import annotations

import os
import re
import shlex
from pathlib import Path

SENSIVEL = re.compile(r"(^|[\\/])(\.env(\..*)?|\.git[\\/]config|\.ssh|\.aws|\.gnupg|id_rsa|id_ed25519|credentials|secrets?\.[a-z]+|"
                      r".*\.(pem|key|pfx|p12|kdbx))($|[\\/])", re.I)
META_SHELL = re.compile(r"[;&|<>`\n]|\$\(|\$\{|%[A-Za-z_]+%")
CATASTROFICO = re.compile(
    r"(\brm\s+(-[a-z]*r[a-z]*f|-[a-z]*f[a-z]*r|--recursive)[^\n]*\s(/|~|\$HOME|[A-Za-z]:[\\/]?)(\s|$)|\bformat\s+[a-z]:|\bmkfs\b|"
    r"\bdd\s+[^\n]*of=/dev/|:\(\)\s*\{|\bshutdown\b|\bdel\s+/[sfq][^\n]*[A-Za-z]:\\?\s*$|\brd\s+/s[^\n]*[A-Za-z]:\\?\s*$)", re.I)

IRREVERSIVEIS = {"rm", "rmdir", "del", "erase", "rd", "shred", "truncate", "mv", "move", "chmod", "chown", "kill", "taskkill",
                 "reg", "sc", "schtasks", "sudo", "runas", "powershell", "pwsh", "cmd", "bash", "sh", "zsh"}
REDE = {"curl", "wget", "ssh", "scp", "sftp", "ftp", "nc", "ncat", "telnet", "invoke-webrequest", "iwr", "irm", "rsync"}
INSTALAR = {"pip", "pip3", "pipx", "npm", "pnpm", "yarn", "npx", "winget", "choco", "scoop", "apt", "apt-get", "brew", "dnf",
            "cargo", "gem", "composer", "uv", "poetry", "conda"}
GIT_LEITURA = {"status", "diff", "log", "show", "rev-parse", "ls-files", "blame", "shortlog", "describe", "remote", "config"}
GIT_REDE = {"push", "pull", "fetch", "clone", "remote", "submodule"}
LEITURA = {"ls", "dir", "cat", "type", "head", "tail", "wc", "grep", "rg", "pwd", "echo", "which", "where", "tree", "stat",
           "file", "diff", "sort", "uniq", "cut", "basename", "dirname", "realpath"}
NPM_SEGUROS = {"test", "lint", "build", "typecheck", "check", "format:check"}


def _dentro(pasta: Path, alvo: str) -> bool:
    try:
        p = Path(alvo).expanduser()
        p = p if p.is_absolute() else (pasta / p)
        p.resolve().relative_to(pasta.resolve())
        return True
    except (ValueError, OSError):
        return False


def _caminhos_do_comando(args: list[str]) -> list[str]:
    return [a for a in args if a and not a.startswith("-") and (("/" in a) or ("\\" in a) or a.startswith("~") or a == ".." or a.startswith(".."))]


def classificar_bash(comando: str, pasta: Path, extras_seguros: str = "") -> dict:
    cmd = str(comando or "").strip()
    if not cmd:
        return {"acao": "humano", "classe": "desconhecido", "motivo": "comando não identificado"}
    if CATASTROFICO.search(cmd):
        return {"acao": "negar", "classe": "irreversivel", "motivo": "comando destrutivo de alto impacto"}
    if META_SHELL.search(cmd):
        return {"acao": "humano", "classe": "execucao", "motivo": "encadeia comandos ou redireciona saída"}
    try:
        partes = shlex.split(cmd, posix=(os.name != "nt"))
    except ValueError:
        return {"acao": "humano", "classe": "desconhecido", "motivo": "comando mal formado"}
    if not partes:
        return {"acao": "humano", "classe": "desconhecido", "motivo": "comando vazio"}
    prog = Path(partes[0]).name.lower().removesuffix(".exe").removesuffix(".cmd")
    args = partes[1:]
    baixos = [a.lower() for a in args]
    for c in _caminhos_do_comando(args):
        if not _dentro(pasta, c):
            return {"acao": "humano", "classe": "fora_do_workspace", "motivo": f"toca caminho fora do workspace: {c[:60]}"}
    if any(SENSIVEL.search(a) for a in args):
        return {"acao": "humano", "classe": "sensivel", "motivo": "envolve arquivo de credenciais/segredos"}
    if prog in REDE:
        return {"acao": "humano", "classe": "rede", "motivo": f"{prog} acessa a rede"}
    if prog in IRREVERSIVEIS:
        return {"acao": "humano", "classe": "irreversivel", "motivo": f"{prog} pode apagar ou alterar sem volta"}
    if prog == "git":
        sub = next((a for a in baixos if not a.startswith("-")), "")
        if sub in GIT_REDE and sub not in ("remote",):
            return {"acao": "humano", "classe": "rede", "motivo": f"git {sub} fala com o servidor remoto"}
        if sub in GIT_LEITURA and not (sub in ("config", "remote") and len(baixos) > 2):
            return {"acao": "permitir", "classe": "leitura", "motivo": f"git {sub} só lê"}
        return {"acao": "humano", "classe": "irreversivel", "motivo": f"git {sub or '?'} altera o repositório"}
    if prog in INSTALAR:
        if prog in ("npm", "pnpm", "yarn") and baixos[:1] == ["run"] and len(baixos) > 1 and baixos[1] in NPM_SEGUROS:
            return {"acao": "permitir", "classe": "verificacao", "motivo": f"{prog} run {baixos[1]}"}
        if prog in ("npm", "pnpm", "yarn") and baixos[:1] in (["test"], ["t"]):
            return {"acao": "permitir", "classe": "verificacao", "motivo": f"{prog} test"}
        return {"acao": "humano", "classe": "instalacao", "motivo": f"{prog} instala ou executa pacotes de terceiros"}
    if prog in ("python", "python3", "py"):
        if baixos[:2] in (["-m", "unittest"], ["-m", "pytest"], ["-m", "compileall"], ["-m", "py_compile"], ["-m", "mypy"],
                          ["-m", "ruff"]) and "-c" not in baixos:
            return {"acao": "permitir", "classe": "verificacao", "motivo": f"python {' '.join(baixos[:2])}"}
        return {"acao": "humano", "classe": "execucao", "motivo": "executa código arbitrário"}
    if prog in ("pytest", "mypy", "tsc", "eslint", "flake8") or (prog == "ruff" and baixos[:1] in (["check"], ["--version"])):
        return {"acao": "permitir", "classe": "verificacao", "motivo": f"{prog} verifica sem alterar"}
    if prog == "cargo" and baixos[:1] in (["test"], ["check"], ["build"]):
        return {"acao": "permitir", "classe": "verificacao", "motivo": f"cargo {baixos[0]}"}
    if prog == "go" and baixos[:1] in (["test"], ["vet"], ["build"]):
        return {"acao": "permitir", "classe": "verificacao", "motivo": f"go {baixos[0]}"}
    if prog == "node" and baixos[:1] == ["--check"]:
        return {"acao": "permitir", "classe": "verificacao", "motivo": "node --check só valida sintaxe"}
    if prog in LEITURA:
        if prog == "find" or any(a in ("-delete", "-exec", "-execdir") for a in baixos):
            return {"acao": "humano", "classe": "execucao", "motivo": "find com ação"}
        return {"acao": "permitir", "classe": "leitura", "motivo": f"{prog} só lê"}
    extra = {x.strip().lower() for x in str(extras_seguros).split(",") if x.strip()}
    if prog in extra:
        return {"acao": "permitir", "classe": "configurado", "motivo": f"{prog} está na sua lista de seguros"}
    return {"acao": "humano", "classe": "desconhecido", "motivo": f"não reconheço '{prog}' como rotina segura"}


def _caminho_do_evento(d: dict) -> str:
    meta = d.get("metadata") if isinstance(d.get("metadata"), dict) else {}
    for chave in ("filePath", "filepath", "path", "file"):
        if meta.get(chave):
            return str(meta[chave])
    pat = d.get("pattern")
    if isinstance(pat, list) and pat:
        pat = pat[0]
    return str(pat or "")


def _comando_do_evento(d: dict) -> str:
    meta = d.get("metadata") if isinstance(d.get("metadata"), dict) else {}
    if meta.get("command"):
        return str(meta["command"])
    pat = d.get("pattern")
    if isinstance(pat, list):
        pat = " ".join(str(x) for x in pat)
    if pat:
        return str(pat)
    titulo = str(d.get("title") or "")
    m = re.match(r"^\s*(?:bash|shell|run|command)\s*[:\-]\s*(.+)$", titulo, re.I)
    return m.group(1) if m else ""


def decidir(d: dict, pasta: Path, extras_seguros: str = "") -> dict:
    """`d` é o evento bruto de permissão do LunderCode Core. Devolve {acao, classe, motivo}."""
    tipo = str(d.get("type") or "").lower()
    pasta = Path(pasta)
    if tipo in ("edit", "write", "patch", "multiedit", "read"):
        alvo = _caminho_do_evento(d)
        if not alvo:
            return {"acao": "humano", "classe": "desconhecido", "motivo": "arquivo não identificado"}
        if SENSIVEL.search(alvo):
            return {"acao": "humano", "classe": "sensivel", "motivo": "arquivo de credenciais/segredos"}
        if not _dentro(pasta, alvo):
            return {"acao": "humano", "classe": "fora_do_workspace", "motivo": f"fora do workspace: {alvo[:60]}"}
        return {"acao": "permitir", "classe": "edicao" if tipo != "read" else "leitura", "motivo": "dentro do workspace"}
    if tipo in ("bash", "shell", "command"):
        return classificar_bash(_comando_do_evento(d), pasta, extras_seguros)
    if tipo in ("webfetch", "websearch", "fetch", "web"):
        return {"acao": "humano", "classe": "rede", "motivo": "acesso à internet"}
    return {"acao": "humano", "classe": "desconhecido", "motivo": f"tipo de permissão '{tipo or '?'}' não está na lista segura"}
