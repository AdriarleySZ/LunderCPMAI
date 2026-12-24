"""Mochi: o companheiro da LunderCode (ideia inspirada no Coucou, MIT, https://github.com/Louis-CFM/coucou; código próprio).

Mostra o que os agentes do Claude Code estão fazendo e deixa você aprovar ou negar pedidos de permissão pela interface.
Funciona com *hooks* do Claude Code: um pequeno script (`hook_claude.py`) avisa a LunderCode; se a LunderCode não estiver aberta,
o script sai na hora e o Claude Code segue normalmente, sem travar.
"""

import json
import os
import secrets
import shutil
import sys
import threading
import time
from pathlib import Path

EVENTOS = ("PermissionRequest", "Notification", "Stop", "UserPromptSubmit")
MARCA = "hook_claude.py"          # comandos da LunderCode contêm um destes nomes: é assim que a gente os acha para remover
MARCAS = (MARCA, "LunderCodeHook.exe")
ESPERA_MAX = 110                  # segundos que o pedido espera sua resposta; depois o Claude Code mostra o diálogo normal


def script_hook() -> Path:
    return Path(__file__).resolve().with_name(MARCA)


def _resumo(ferramenta: str, entrada) -> str:
    if not isinstance(entrada, dict):
        return str(entrada or "")[:300]
    for k in ("command", "file_path", "path", "url", "pattern", "query", "description"):
        if entrada.get(k):
            return str(entrada[k])[:400]
    return json.dumps(entrada, ensure_ascii=False)[:400]


class Mochi:
    def __init__(self):
        self._lock = threading.Lock()
        self._pendentes: dict[str, dict] = {}
        self._eventos: list[dict] = []
        self._sessoes: dict[str, dict] = {}

    # ---------- entrada: eventos vindos dos hooks ----------

    def _registrar(self, tipo: str, dados: dict, texto: str = "") -> None:
        sid = str(dados.get("session_id") or "?")[:12]
        agora = time.time()
        pasta = Path(str(dados.get("cwd") or "")).name or "agente"
        with self._lock:
            s = self._sessoes.setdefault(sid, {"id": sid, "pasta": pasta, "estado": "parado", "t": agora, "inicio": agora})
            s["t"] = agora
            s["pasta"] = pasta
            if tipo == "UserPromptSubmit":
                s["estado"] = "trabalhando"
            elif tipo == "Stop":
                s["estado"] = "parado"
            elif tipo == "Notification":
                s["estado"] = "espera"
            self._eventos.append({"t": agora, "tipo": tipo, "sessao": sid, "pasta": pasta, "texto": texto[:200]})
            del self._eventos[:-40]
            for k in [k for k, v in self._sessoes.items() if agora - v["t"] > 6 * 3600]:
                del self._sessoes[k]

    def evento(self, dados: dict) -> dict:
        """Chamado pelo servidor quando o hook avisa algo. Em PermissionRequest espera a decisão do usuário."""
        tipo = str(dados.get("hook_event_name") or "")
        if tipo not in EVENTOS:
            return {}
        if tipo != "PermissionRequest":
            self._registrar(tipo, dados, str(dados.get("message") or dados.get("prompt") or "")[:200])
            return {}
        ferramenta = str(dados.get("tool_name") or "ferramenta")
        pid = secrets.token_hex(4)
        item = {"id": pid, "ferramenta": ferramenta, "resumo": _resumo(ferramenta, dados.get("tool_input")),
                "sessao": str(dados.get("session_id") or "?")[:12], "pasta": Path(str(dados.get("cwd") or "")).name or "agente",
                "t": time.time(), "decisao": None, "_ev": threading.Event()}
        with self._lock:
            self._pendentes[pid] = item
        self._registrar("PermissionRequest", dados, f"{ferramenta}: {item['resumo']}"[:200])
        item["_ev"].wait(ESPERA_MAX)
        with self._lock:
            self._pendentes.pop(pid, None)
        if item["decisao"] == "permitir":
            return {"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": {"behavior": "allow"}}}
        if item["decisao"] == "negar":
            return {"hookSpecificOutput": {"hookEventName": "PermissionRequest",
                                           "decision": {"behavior": "deny", "message": "Negado pela LunderCode (Mochi)."}}}
        return {}   # sem resposta: o Claude Code pergunta no terminal como sempre

    # ---------- saída: para a interface ----------

    def decidir(self, pid: str, permitir: bool) -> bool:
        with self._lock:
            item = self._pendentes.get(pid)
            if not item or item["decisao"]:
                return False
            item["decisao"] = "permitir" if permitir else "negar"
        item["_ev"].set()
        return True

    def estado(self) -> dict:
        agora = time.time()
        with self._lock:
            pend = [{k: v for k, v in p.items() if not k.startswith("_")} for p in self._pendentes.values() if not p["decisao"]]
            ses = [dict(s, ha=int(agora - s["inicio"])) for s in sorted(self._sessoes.values(), key=lambda x: -x["t"])]
            ev = list(self._eventos[-12:])
        return {"pendentes": pend, "sessoes": ses, "eventos": ev, "agora": agora}


# ---------- instalar / remover os hooks em ~/.claude/settings.json ----------

def comando_hook() -> str:
    if getattr(sys, "frozen", False):   # LunderCode.exe: o hook é o LunderCodeHook.exe (console) que vem embutido; copiamos para a pasta de dados
        try:
            from .config import pasta_dados
            origem = Path(getattr(sys, "_MEIPASS", ".")) / "LunderCodeHook.exe"
            destino = pasta_dados() / "LunderCodeHook.exe"
            if origem.is_file() and (not destino.is_file() or destino.stat().st_size != origem.stat().st_size):
                shutil.copy2(origem, destino)
            if destino.is_file():
                return f'"{destino}"'
        except OSError:
            pass
    py, sc = sys.executable or "python", str(script_hook())
    return f'"{py}" "{sc}"'


def _ler(caminho: Path) -> dict:
    try:
        dados = json.loads(caminho.read_text("utf-8"))
        return dados if isinstance(dados, dict) else {}
    except (OSError, ValueError):
        return {}


def _sem_lundercode(lista: list) -> list:
    saida = []
    for grupo in lista:
        hooks = [h for h in (grupo.get("hooks") or []) if not any(m in str(h.get("command", "")) for m in MARCAS)] if isinstance(grupo, dict) else []
        if isinstance(grupo, dict) and hooks:
            saida.append(dict(grupo, hooks=hooks))
        elif not isinstance(grupo, dict):
            saida.append(grupo)
    return saida


def calcular(configuracao: dict, instalar: bool) -> dict:
    """Devolve uma cópia da configuração com os hooks da LunderCode adicionados (ou removidos)."""
    novo = json.loads(json.dumps(configuracao))
    hooks = novo.get("hooks") if isinstance(novo.get("hooks"), dict) else {}
    for ev in EVENTOS:
        lista = _sem_lundercode(hooks.get(ev) or []) if isinstance(hooks.get(ev), list) else []
        if instalar:
            timeout = ESPERA_MAX + 10 if ev == "PermissionRequest" else 10
            lista.append({"hooks": [{"type": "command", "command": comando_hook(), "timeout": timeout}]})
        if lista:
            hooks[ev] = lista
        else:
            hooks.pop(ev, None)
    if hooks:
        novo["hooks"] = hooks
    else:
        novo.pop("hooks", None)
    return novo


def caminho_settings() -> Path:
    return Path.home() / ".claude" / "settings.json"


def instalado(caminho: Path | None = None) -> bool:
    hooks = _ler(caminho or caminho_settings()).get("hooks")
    return isinstance(hooks, dict) and any(m in json.dumps(v) for m in MARCAS for v in hooks.values())


def previa(instalar: bool, caminho: Path | None = None) -> dict:
    caminho = caminho or caminho_settings()
    antes = _ler(caminho)
    depois = calcular(antes, instalar)
    import difflib
    a = json.dumps(antes, indent=2, ensure_ascii=False, sort_keys=True).splitlines()
    b = json.dumps(depois, indent=2, ensure_ascii=False, sort_keys=True).splitlines()
    dif = "\n".join(difflib.unified_diff(a, b, "settings.json (atual)", "settings.json (novo)", lineterm="", n=2))
    return {"arquivo": str(caminho), "existe": caminho.is_file(), "diferenca": dif or "(nenhuma mudança)", "instalado": instalado(caminho)}


def aplicar(instalar: bool, caminho: Path | None = None) -> dict:
    """Faz cópia de segurança do arquivo e grava a nova configuração."""
    caminho = caminho or caminho_settings()
    if caminho.is_file():
        try:
            json.loads(caminho.read_text("utf-8"))
        except (OSError, ValueError):
            return {"ok": False, "erro": f"{caminho} não é um JSON válido; corrija-o antes (nada foi alterado)."}
        shutil.copy2(caminho, caminho.with_name(caminho.name + f".lundercode-backup-{int(time.time())}"))
    novo = calcular(_ler(caminho), instalar)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tmp = caminho.with_name(caminho.name + ".lundercode-tmp")
    tmp.write_text(json.dumps(novo, indent=2, ensure_ascii=False) + "\n", "utf-8")
    os.replace(tmp, caminho)
    return {"ok": True, "instalado": instalado(caminho), "arquivo": str(caminho)}
