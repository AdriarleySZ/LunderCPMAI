"""Controle de janelas e programas: listar, abrir, minimizar, maximizar, restaurar, focar, fechar e encerrar.

Segurança (este módulo mexe em programas do usuário, então tem travas):
  - processos do sistema (explorer, svchost, winlogon, systemd...) e a própria LunderCode (com os "pais" dela) nunca são fechados;
  - só mexe em processos do mesmo usuário;
  - "fechar" manda o pedido de fechamento para a janela (o programa pode perguntar se quer salvar);
    "encerrar" (à força) só roda com forcar=True, e quem chama pede a confirmação do usuário antes;
  - consulta curta ou ampla demais ("a", "chrome edge firefox ...") é recusada;
  - abrir programa só aceita nome simples (sem caminho, sem .bat/.cmd/.ps1 etc.).
"""

import os
import re
import shutil
import subprocess
import sys
import time
import unicodedata

try:
    import psutil
except ImportError:   # sem psutil só dá para listar/agir em janelas (Windows/Linux), não em processos
    psutil = None

EH_WINDOWS = os.name == "nt"
EH_MAC = sys.platform == "darwin"
OPERACOES = ("minimizar", "maximizar", "restaurar", "focar", "fechar", "encerrar")
MAX_ALVOS = 12

# nunca fechar (nomes sem ".exe", em minúsculas)
PROTEGIDOS = {
    "system", "system idle process", "registry", "memory compression", "smss", "csrss", "wininit", "winlogon", "services",
    "lsass", "svchost", "dwm", "explorer", "fontdrvhost", "sihost", "taskhostw", "ctfmon", "searchhost", "searchindexer",
    "startmenuexperiencehost", "shellexperiencehost", "runtimebroker", "audiodg", "wudfhost", "spoolsv", "msmpeng",
    "securityhealthservice", "securityhealthsystray", "textinputhost", "applicationframehost", "conhost", "lockapp",
    "init", "systemd", "launchd", "kernel_task", "loginwindow", "windowserver", "dbus-daemon", "xorg", "xwayland",
    "gnome-shell", "kwin_x11", "kwin_wayland", "plasmashell", "pipewire", "pulseaudio", "networkmanager", "sshd",
}
PROTEGIDOS_JANELA = PROTEGIDOS - {"explorer"}   # janelas do Explorador de Arquivos podem ser minimizadas/fechadas

# nomes que o usuário fala -> nomes de processo
ALIAS = {
    "bloco de notas": ["notepad"], "notepad": ["notepad"], "calculadora": ["calculatorapp", "calculator", "calc", "gnome-calculator"],
    "chrome": ["chrome", "google-chrome"], "google chrome": ["chrome", "google-chrome"], "navegador": ["chrome", "msedge", "firefox", "brave"],
    "edge": ["msedge"], "firefox": ["firefox"], "brave": ["brave"], "opera": ["opera"],
    "spotify": ["spotify"], "discord": ["discord"], "whatsapp": ["whatsapp"], "telegram": ["telegram"], "steam": ["steam"],
    "word": ["winword"], "excel": ["excel"], "powerpoint": ["powerpnt"], "outlook": ["outlook"],
    "vscode": ["code"], "vs code": ["code"], "visual studio code": ["code"], "paint": ["mspaint"],
    "explorador": ["explorer"], "explorador de arquivos": ["explorer"], "arquivos": ["explorer", "nautilus", "dolphin"],
    "terminal": ["windowsterminal", "wt", "gnome-terminal", "konsole"], "prompt": ["cmd"], "powershell": ["powershell", "pwsh"],
    "blender": ["blender"], "obs": ["obs64", "obs"], "vlc": ["vlc"],
    "gerenciador de tarefas": ["taskmgr"],
}
EXT_PROIBIDAS = {".bat", ".cmd", ".ps1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".msi", ".reg", ".scr", ".com", ".hta", ".lnk", ".sh", ".py"}


class ErroJanela(Exception):
    pass


def normalizar(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn").lower().strip()


def _sem_exe(nome: str) -> str:
    n = normalizar(nome)
    return n[:-4] if n.endswith(".exe") else n


# ---------------------------------------------------------------- processos

def _pids_proprios() -> set[int]:
    pids = {os.getpid()}
    if psutil:
        try:
            pids |= {p.pid for p in psutil.Process().parents()}
        except psutil.Error:
            pass
    return pids


def _usuario() -> str | None:
    try:
        return psutil.Process().username() if psutil else None
    except psutil.Error:
        return None


def processos() -> list[dict]:
    """Processos do usuário atual (nome sem .exe, em minúsculas)."""
    if not psutil:
        return []
    eu = _usuario()
    saida = []
    for p in psutil.process_iter(["pid", "name", "username"]):
        try:
            if eu and p.info.get("username") and p.info["username"] != eu:
                continue
            nome = p.info.get("name") or ""
            if nome:
                saida.append({"pid": p.info["pid"], "nome": _sem_exe(nome)})
        except psutil.Error:
            continue
    return saida


def _processos_por_caminho(nomes: list[str]) -> list[dict]:
    """Fallback: acha processos cujo executável/argv[0] tem o nome pedido.

    No Linux, executar um symlink com outro nome deixa /proc/<pid>/comm apontando para o
    alvo (ex.: "sleep"), mas argv[0] guarda o nome pelo qual o usuário chamou o programa.
    """
    if not psutil:
        return []
    eu = _usuario()
    achados: dict[int, dict] = {}
    for p in psutil.process_iter(["pid", "name", "username", "exe", "cmdline"]):
        try:
            if eu and p.info.get("username") and p.info["username"] != eu:
                continue
            candidatos = [p.info.get("name") or ""]
            exe = p.info.get("exe") or ""
            if exe:
                candidatos.append(os.path.basename(exe))
            cmdline = p.info.get("cmdline") or []
            for arg in cmdline:
                texto = str(arg or "")
                if texto and not texto.startswith("-"):
                    candidatos.append(os.path.basename(texto))
            for candidato in candidatos:
                nome = _sem_exe(candidato)
                if nome and _casa(nome, nomes):
                    achados[p.info["pid"]] = {"pid": p.info["pid"], "nome": nome}
                    break
        except psutil.Error:
            continue
    return list(achados.values())


def candidatos(consulta: str) -> list[str]:
    """Nomes de processo que a consulta pode significar ("bloco de notas" -> notepad)."""
    q = normalizar(consulta)
    q = re.sub(r"^(?:o|a|os|as|um|uma|programa|app|aplicativo|janela)\s+", "", q).strip()
    if q in ALIAS:
        return list(ALIAS[q])
    return [q, q.replace(" ", "")] if q else []


def _validar_consulta(consulta: str) -> list[str]:
    nomes = [n for n in candidatos(consulta) if n]
    if not nomes or all(len(n) < 3 for n in nomes):
        raise ErroJanela("diga o nome do programa (pelo menos 3 letras).")
    if re.search(r"[\\/;|&<>`$]", consulta):
        raise ErroJanela("nome de programa inválido.")
    return nomes


def _casa(nome_proc: str, nomes: list[str]) -> bool:
    # O kernel trunca o nome do processo em 15 caracteres (comum em symlinks renomeados no Linux),
    # então também aceitamos quando o nome do processo é o começo do nome pedido.
    return any(n and (nome_proc == n or (len(n) >= 4 and n in nome_proc)
                      or (len(nome_proc) >= 12 and nome_proc in n))
               for n in nomes)


# ---------------------------------------------------------------- janelas (por sistema)

def _win_api():
    import ctypes
    from ctypes import wintypes
    return ctypes, wintypes, ctypes.windll.user32


def _win_janelas() -> list[dict]:
    ctypes, wintypes, u32 = _win_api()
    saida: list[dict] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def ver(hwnd, _):
        if not u32.IsWindowVisible(hwnd):
            return True
        n = u32.GetWindowTextLengthW(hwnd)
        if n == 0 or (u32.GetWindowLongW(hwnd, -20) & 0x80):    # sem título ou janela de ferramenta
            return True
        oculta = wintypes.DWORD(0)
        try:
            ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(oculta), ctypes.sizeof(oculta))   # janela "escondida" do Windows 10/11
        except Exception:
            pass
        if oculta.value:
            return True
        buf = ctypes.create_unicode_buffer(n + 1)
        u32.GetWindowTextW(hwnd, buf, n + 1)
        pid = wintypes.DWORD(0)
        u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        saida.append({"id": str(int(hwnd or 0)), "titulo": buf.value, "pid": int(pid.value), "minimizada": bool(u32.IsIconic(hwnd))})
        return True

    u32.EnumWindows(ver, 0)
    return saida


def _win_agir(ident: str, operacao: str) -> None:
    ctypes, wintypes, u32 = _win_api()
    h = wintypes.HWND(int(ident))
    if operacao == "minimizar":
        u32.ShowWindow(h, 6)
    elif operacao == "maximizar":
        u32.ShowWindow(h, 3)
    elif operacao == "restaurar":
        u32.ShowWindow(h, 9)
    elif operacao == "focar":
        if u32.IsIconic(h):
            u32.ShowWindow(h, 9)
        u32.keybd_event(0x12, 0, 0, 0)       # um toque em ALT libera o Windows a trocar o foco
        u32.keybd_event(0x12, 0, 2, 0)
        u32.SetForegroundWindow(h)
    elif operacao == "fechar":
        u32.PostMessageW(h, 0x0010, 0, 0)   # WM_CLOSE: o programa decide se pergunta para salvar


def _rodar(cmd: list[str], timeout: int = 8) -> str:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ErroJanela(f"não consegui rodar {cmd[0]}: {e}") from None
    return r.stdout


def _linux_janelas() -> list[dict]:
    if not shutil.which("wmctrl"):
        return []
    saida = []
    for linha in _rodar(["wmctrl", "-lp"]).splitlines():
        partes = linha.split(None, 4)
        if len(partes) >= 5 and partes[1] != "-1":
            saida.append({"id": partes[0], "titulo": partes[4].strip(), "pid": int(partes[2]) if partes[2].isdigit() else 0, "minimizada": None})
    return saida


def _linux_agir(ident: str, operacao: str) -> None:
    if not re.fullmatch(r"0x[0-9a-fA-F]+", ident):
        raise ErroJanela("janela inválida.")
    if operacao == "minimizar":
        if not shutil.which("xdotool"):
            raise ErroJanela("para minimizar no Linux instale o xdotool.")
        _rodar(["xdotool", "windowminimize", ident])
    elif not shutil.which("wmctrl"):
        raise ErroJanela("para controlar janelas no Linux instale o wmctrl.")
    elif operacao == "maximizar":
        _rodar(["wmctrl", "-i", "-r", ident, "-b", "add,maximized_vert,maximized_horz"])
    elif operacao == "restaurar":
        _rodar(["wmctrl", "-i", "-r", ident, "-b", "remove,maximized_vert,maximized_horz"])
        _rodar(["wmctrl", "-i", "-a", ident])
    elif operacao == "focar":
        _rodar(["wmctrl", "-i", "-a", ident])
    elif operacao == "fechar":
        _rodar(["wmctrl", "-i", "-c", ident])


def _mac_janelas() -> list[dict]:
    texto = _rodar(["osascript", "-e", 'tell application "System Events" to get name of (processes where background only is false)'])
    return [{"id": n.strip(), "titulo": n.strip(), "pid": 0, "minimizada": None} for n in texto.split(",") if n.strip()]


def _mac_agir(ident: str, operacao: str) -> None:
    if not re.fullmatch(r"[\w .()+-]{1,60}", ident):
        raise ErroJanela("nome de aplicativo inválido.")
    if operacao in ("minimizar", "restaurar"):
        valor = "true" if operacao == "minimizar" else "false"
        _rodar(["osascript", "-e", f'tell application "System Events" to tell process "{ident}" to set value of attribute "AXMinimized" of windows to {valor}'])
    elif operacao == "focar":
        _rodar(["osascript", "-e", f'tell application "{ident}" to activate'])
    elif operacao == "fechar":
        _rodar(["osascript", "-e", f'tell application "{ident}" to quit'])
    else:
        raise ErroJanela("maximizar não é suportado no macOS.")


def janelas() -> list[dict]:
    """Janelas abertas e visíveis: {id, titulo, pid, processo, minimizada}."""
    try:
        if EH_WINDOWS:
            lista = _win_janelas()
        elif EH_MAC:
            lista = _mac_janelas()
        else:
            lista = _linux_janelas()
    except ErroJanela:
        raise
    except Exception as e:
        raise ErroJanela(f"não consegui listar as janelas: {e}") from None
    nomes = {p["pid"]: p["nome"] for p in processos()}
    proprios = _pids_proprios()
    for j in lista:
        j["processo"] = nomes.get(j["pid"], _sem_exe(j["titulo"]) if EH_MAC else "")
        j["propria"] = j["pid"] in proprios
    return lista


def _agir_janela(j: dict, operacao: str) -> None:
    if EH_WINDOWS:
        _win_agir(j["id"], operacao)
    elif EH_MAC:
        _mac_agir(j["id"], operacao)
    else:
        _linux_agir(j["id"], operacao)


# ---------------------------------------------------------------- ações

def achar(consulta: str) -> dict:
    """Janelas e processos que casam com a consulta (para mostrar antes de agir)."""
    nomes = _validar_consulta(consulta)
    q = normalizar(consulta)
    try:
        js = janelas()
    except ErroJanela:
        js = []
    achadas = [j for j in js if _casa(_sem_exe(j["processo"]), nomes) or (len(q) >= 4 and q in normalizar(j["titulo"]))]
    procs = [p for p in processos() if _casa(p["nome"], nomes)]
    if not procs:
        procs = _processos_por_caminho(nomes)
    return {"janelas": achadas, "processos": procs}


def agir(consulta: str, operacao: str, forcar: bool = False) -> dict:
    """Executa a operação. Devolve {ok, mensagem, ...}. 'encerrar' sem forcar só diz o que faria (precisa_confirmar)."""
    if operacao not in OPERACOES:
        raise ErroJanela(f"operação desconhecida: {operacao}.")
    achado = achar(consulta)
    proprios = _pids_proprios()
    rotulo = normalizar(consulta)

    if operacao == "encerrar":
        alvos = [p for p in achado["processos"] if p["nome"] not in PROTEGIDOS and p["pid"] not in proprios]
        if not alvos:
            bloqueados = [p for p in achado["processos"] if p["nome"] in PROTEGIDOS or p["pid"] in proprios]
            if bloqueados:
                return {"ok": False, "mensagem": f"'{rotulo}' é um processo do sistema ou da própria LunderCode: não vou encerrar."}
            return {"ok": False, "mensagem": f"Não achei nenhum programa '{rotulo}' rodando."}
        if len(alvos) > MAX_ALVOS:
            return {"ok": False, "mensagem": f"'{rotulo}' casa com {len(alvos)} processos: seja mais específico."}
        nomes = sorted({p["nome"] for p in alvos})
        if not forcar:
            return {"ok": False, "precisa_confirmar": True, "nomes": nomes, "pids": [p["pid"] for p in alvos],
                    "mensagem": f"Vou encerrar à força: {', '.join(nomes)} ({len(alvos)} processo(s))."}
        if not psutil:
            raise ErroJanela("para encerrar programas instale o psutil (pip install psutil).")
        feitos = 0
        for p in alvos:
            try:
                pr = psutil.Process(p["pid"])
                pr.terminate()
                try:
                    pr.wait(3)
                except psutil.TimeoutExpired:
                    pr.kill()
                feitos += 1
            except psutil.Error:
                continue
        return {"ok": feitos > 0, "encerrados": feitos, "mensagem": f"Encerrei {feitos} processo(s) de {', '.join(nomes)}."}

    alvos = [j for j in achado["janelas"] if not j.get("propria") and _sem_exe(j["processo"]) not in PROTEGIDOS_JANELA]
    if not alvos:
        if achado["janelas"]:
            return {"ok": False, "mensagem": "Essa janela é do sistema ou da própria LunderCode: não mexo nela."}
        extra = " Ele roda em segundo plano: diga 'encerra' para forçar." if achado["processos"] and operacao == "fechar" else ""
        return {"ok": False, "mensagem": f"Não achei janela aberta de '{rotulo}'.{extra}"}
    if len(alvos) > MAX_ALVOS:
        return {"ok": False, "mensagem": f"'{rotulo}' casa com {len(alvos)} janelas: seja mais específico."}
    feitos = 0
    for j in alvos:
        _agir_janela(j, operacao)
        feitos += 1
    verbo = {"minimizar": "Minimizei", "maximizar": "Maximizei", "restaurar": "Restaurei", "focar": "Trouxe para frente", "fechar": "Pedi para fechar"}[operacao]
    return {"ok": True, "afetadas": feitos, "mensagem": f"{verbo} {feitos} janela(s) de {rotulo}."}


def agir_por_id(ident: str, operacao: str) -> dict:
    """Usado pela interface (lista de janelas): age numa janela específica."""
    if operacao not in OPERACOES or operacao == "encerrar":
        raise ErroJanela("operação inválida.")
    alvo = next((j for j in janelas() if j["id"] == str(ident)), None)
    if not alvo:
        return {"ok": False, "mensagem": "Essa janela não existe mais."}
    if alvo.get("propria") or _sem_exe(alvo["processo"]) in PROTEGIDOS_JANELA:
        return {"ok": False, "mensagem": "Essa janela é do sistema ou da própria LunderCode: não mexo nela."}
    _agir_janela(alvo, operacao)
    return {"ok": True, "mensagem": "Feito."}


def abrir(nome: str) -> dict:
    """Abre um programa pelo nome simples (ex.: 'spotify', 'bloco de notas'). Sem caminho e sem scripts."""
    bruto = normalizar(nome)
    if not re.fullmatch(r"[\w .+-]{2,40}", bruto) or os.path.splitext(bruto)[1] in EXT_PROIBIDAS:
        raise ErroJanela("nome de programa inválido.")
    opcoes = ALIAS.get(re.sub(r"^(?:o|a|programa|app|aplicativo)\s+", "", bruto), []) + [bruto, bruto.replace(" ", "")]
    for o in opcoes:
        try:
            if EH_WINDOWS:
                os.startfile(o)   # type: ignore[attr-defined]   # ShellExecute: acha programas instalados (App Paths) e apelidos como 'calc'
                return {"ok": True, "mensagem": f"Abrindo {bruto}."}
            if EH_MAC:
                if subprocess.run(["open", "-a", o], capture_output=True, timeout=10).returncode == 0:
                    return {"ok": True, "mensagem": f"Abrindo {bruto}."}
                continue
            exe = shutil.which(o)
            if exe:
                subprocess.Popen([exe], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
                return {"ok": True, "mensagem": f"Abrindo {bruto}."}
        except (OSError, subprocess.SubprocessError):
            continue
    return {"ok": False, "mensagem": f"Não achei o programa '{bruto}' neste computador."}


def resumo_janelas(limite: int = 15) -> str:
    js = [j for j in janelas() if not j.get("propria")]
    if not js:
        return "Não vi nenhuma janela aberta (ou o sistema não permite listar)."
    nomes = []
    for j in js:
        n = j["processo"] or j["titulo"]
        if n and n not in nomes:
            nomes.append(n)
    extra = f" e mais {len(nomes) - limite}" if len(nomes) > limite else ""
    return "Abertos agora: " + ", ".join(nomes[:limite]) + extra + "."
