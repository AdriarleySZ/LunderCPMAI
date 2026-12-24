"""Ponte entre o Claude Code e a LunderCode (Mochi). O Claude Code chama este script nos hooks; ele repassa o evento para a LunderCode.

Se a LunderCode não estiver aberta (ou algo falhar), sai em silêncio com código 0 e o Claude Code segue como sempre.
Só biblioteca padrão. Lê a porta e o token em ~/.lundercode/hook.json (ou %APPDATA%/LunderCode/hook.json).
"""

import json
import os
import sys
import urllib.request
from pathlib import Path


def ponte() -> Path:
    base = os.environ.get("APPDATA") if os.name == "nt" else None
    return (Path(base) / "LunderCode" if base else Path.home() / ".lundercode") / "hook.json"


def principal() -> None:
    try:
        dados = json.loads(sys.stdin.read() or "{}")
        info = json.loads(ponte().read_text("utf-8"))
        porta, token = int(info["porta"]), str(info["token"])
        req = urllib.request.Request(f"http://127.0.0.1:{porta}/api/hook", data=json.dumps(dados).encode("utf-8"),
                                     headers={"Content-Type": "application/json", "X-LunderCode-Token": token})
        espera = 125 if dados.get("hook_event_name") == "PermissionRequest" else 3
        with urllib.request.urlopen(req, timeout=espera) as r:
            saida = json.loads(r.read().decode("utf-8") or "{}")
        if saida:
            sys.stdout.write(json.dumps(saida))
    except Exception:
        pass
    sys.exit(0)


if __name__ == "__main__":
    principal()
