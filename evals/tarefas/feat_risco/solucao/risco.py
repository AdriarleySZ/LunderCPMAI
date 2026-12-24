import re
import shlex

PERIGOSOS = {"rm", "rmdir", "del", "format", "mkfs", "dd", "shutdown", "reboot", "sudo", "curl", "wget", "chmod", "chown", "kill"}
SEGUROS = {"ls", "cat", "pwd", "echo", "head", "tail", "wc", "whoami", "date"}
_META = re.compile(r"[;|&><`$\n]")
_RX_PERIGO = re.compile(r"\b(" + "|".join(sorted(PERIGOSOS)) + r")\b", re.I)


def classificar(comando):
    texto = str(comando or "").strip()
    if not texto:
        return "desconhecido"
    if _META.search(texto):
        return "perigoso" if _RX_PERIGO.search(texto) else "desconhecido"
    try:
        partes = shlex.split(texto)
    except ValueError:
        return "desconhecido"
    if not partes:
        return "desconhecido"
    prog = partes[0].replace("\\", "/").split("/")[-1].lower()
    if prog in PERIGOSOS:
        return "perigoso"
    if prog in SEGUROS:
        return "seguro"
    if prog == "git":
        sub = next((a for a in partes[1:] if not a.startswith("-")), "")
        if sub in {"status", "diff", "log", "show"}:
            return "seguro"
        if sub in {"push", "reset", "clean", "rebase"}:
            return "perigoso"
    return "desconhecido"
