"""Requisitos para criar jogos/mods: verifica o que está instalado e instala sozinho (Windows, via winget).

Só instala pacotes de uma lista fechada (nada que o modelo invente). O agente sempre pede permissão antes.
"""

import os
import re
import shutil
import subprocess
import sys

# nome amigável -> (programa para testar, id no winget, descrição)
PACOTES = {
    "jdk17": ("java", "EclipseAdoptium.Temurin.17.JDK", "Java JDK 17"),
    "jdk21": ("java", "EclipseAdoptium.Temurin.21.JDK", "Java JDK 21"),
    "git": ("git", "Git.Git", "Git"),
    "python": ("python", "Python.Python.3.12", "Python 3.12"),
    "node": ("node", "OpenJS.NodeJS.LTS", "Node.js LTS"),
    "dotnet": ("dotnet", "Microsoft.DotNet.SDK.8", ".NET SDK 8 (mods em C#, ex.: Hollow Knight)"),
    "blender": ("blender", "BlenderFoundation.Blender", "Blender"),
    "gradle": ("gradle", "Gradle.Gradle", "Gradle (projetos normalmente trazem o gradlew; instale só se precisar)"),
}


class ErroRequisito(Exception):
    pass


def _java_versao() -> str:
    exe = shutil.which("java")
    if not exe:
        return ""
    try:
        p = subprocess.run([exe, "-version"], capture_output=True, text=True, timeout=15)
        return ((p.stderr or "") + (p.stdout or "")).splitlines()[0].strip()
    except (OSError, subprocess.TimeoutExpired, IndexError):
        return ""


def verificar() -> dict:
    """{nome: {"ok": bool, "detalhe": str}} para cada pacote conhecido."""
    saida = {}
    for nome, (prog, _id, desc) in PACOTES.items():
        achou = shutil.which(prog)
        det = desc
        ok = bool(achou)
        if prog == "java" and achou:
            det = _java_versao() or desc
            if nome in ("jdk17", "jdk21"):
                ok = f'"{nome[3:]}.' in det or f'version "{nome[3:]}' in det
        saida[nome] = {"ok": ok, "detalhe": det}
    return saida


def atualizar_path() -> None:
    """Depois de instalar, recarrega o PATH do Windows para este processo achar o programa novo."""
    if sys.platform != "win32":
        return
    try:
        import winreg
        partes = []
        for raiz, sub in ((winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
                          (winreg.HKEY_CURRENT_USER, "Environment")):
            try:
                with winreg.OpenKey(raiz, sub) as k:
                    partes.append(os.path.expandvars(winreg.QueryValueEx(k, "Path")[0]))
            except OSError:
                pass
        if partes:
            os.environ["PATH"] = ";".join(partes + [os.environ.get("PATH", "")])
    except ImportError:
        pass


_ID_WINGET = re.compile(r"^[A-Za-z0-9][A-Za-z0-9+_-]*(\.[A-Za-z0-9+_-]+){1,4}$")


def buscar_winget(consulta: str) -> str:
    consulta = re.sub(r"[^\w .+-]", "", str(consulta or "")).strip()[:60]
    if len(consulta) < 2:
        raise ErroRequisito("diga o que procurar")
    winget = shutil.which("winget")
    if sys.platform != "win32" or not winget:
        raise ErroRequisito("a busca de programas só funciona no Windows com winget.")
    try:
        p = subprocess.run([winget, "search", consulta, "--source", "winget", "--accept-source-agreements", "--disable-interactivity"],
                           capture_output=True, text=True, errors="replace", timeout=60)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ErroRequisito(f"winget falhou: {e}")
    return "\n".join(((p.stdout or "") + (p.stderr or "")).strip().splitlines()[:25])


def instalar(nome: str = "", timeout: int = 1200, winget_id: str = "") -> str:
    """`nome` da lista fechada, ou `winget_id` (qualquer pacote do repositório oficial do winget; o usuário aprova antes)."""
    if winget_id:
        if not _ID_WINGET.match(winget_id):
            raise ErroRequisito("id do winget inválido (ex.: Publisher.Programa)")
        prog, id_, desc = "", winget_id, f"pacote {winget_id}"
    else:
        if nome not in PACOTES:
            raise ErroRequisito("Pacote fora da lista. Permitidos: " + ", ".join(sorted(PACOTES)) + " (ou informe winget_id)")
        prog, id_, desc = PACOTES[nome]
    if sys.platform != "win32":
        raise ErroRequisito(f"Instalação automática só no Windows. Instale manualmente: {desc}.")
    winget = shutil.which("winget")
    if not winget:
        raise ErroRequisito("O winget não está disponível (precisa do Windows 10/11 atualizado e do 'Instalador de Aplicativo' da Microsoft Store).")
    try:
        p = subprocess.run([winget, "install", "--id", id_, "-e", "--silent", "--accept-package-agreements",
                            "--accept-source-agreements", "--disable-interactivity", "--source", "winget"],
                           capture_output=True, text=True, errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired:
        raise ErroRequisito("A instalação passou de 20 minutos e foi interrompida.")
    except OSError as e:
        raise ErroRequisito(f"não consegui rodar o winget: {e}")
    texto = ((p.stdout or "") + (p.stderr or "")).strip()
    ja = "já está instalado" in texto.lower() or "already installed" in texto.lower() or "no available upgrade" in texto.lower()
    if p.returncode != 0 and not ja:
        raise ErroRequisito(f"winget falhou (código {p.returncode}): {texto[-600:]}\nSe pediu administrador, rode a LunderCode como administrador ou instale à mão.")
    atualizar_path()
    achou = shutil.which(prog) if prog else True
    return (f"{desc}: " + ("instalado e encontrado no PATH." if achou else
            "instalado, mas este processo ainda não o enxerga; reinicie a LunderCode para usar.")) + "\n" + texto[-300:]


def hashes_instalador(winget_id: str, timeout: int = 90) -> list[str]:
    """SHA-256 dos instaladores que o winget vai baixar (para conferir no VirusTotal antes de instalar). [] se não der para saber."""
    if not _ID_WINGET.match(winget_id or "") or sys.platform != "win32":
        return []
    winget = shutil.which("winget")
    if not winget:
        return []
    try:
        p = subprocess.run([winget, "show", "--id", winget_id, "-e", "--source", "winget", "--accept-source-agreements", "--disable-interactivity"],
                           capture_output=True, text=True, errors="replace", timeout=timeout)
    except (subprocess.TimeoutExpired, OSError):
        return []
    achados = re.findall(r"SHA-?256\s*:\s*([0-9a-fA-F]{64})", (p.stdout or "") + (p.stderr or ""))
    return list(dict.fromkeys(h.lower() for h in achados))
