"""Limpeza de restos da Mochi (avisos e aprovações do Claude Code), que saiu na 1.8.5.

Quem tinha a Mochi ligada ficou com linhas em ~/.claude/settings.json chamando um script que não existe mais.
Isso faria o Claude Code reclamar a cada ação. Esta limpeza tira só essas linhas (com cópia de segurança)
e apaga os arquivos antigos da pasta de dados. Roda ao abrir a LunderCode e não faz nada se não houver resto.
"""

import json
import os
import shutil
import time
from pathlib import Path

MARCAS = ("hook_claude.py", "LunderCodeHook.exe", 'lundercode_app.py" --hook')   # comandos antigos da Mochi contêm um destes
ARQUIVOS_ANTIGOS = ("LunderCodeHook.exe", "hook.json")                     # hook.json era a ponte da Mochi (agora é instancia.json)


def _da_lundercode(comando) -> bool:
    return any(m in str(comando) for m in MARCAS)


def _limpar_lista(lista: list) -> list:
    saida = []
    for grupo in lista:
        if not isinstance(grupo, dict) or not isinstance(grupo.get("hooks"), list):
            saida.append(grupo)
            continue
        hooks = grupo["hooks"]
        ficam = [h for h in hooks if not (isinstance(h, dict) and _da_lundercode(h.get("command", "")))]
        if len(ficam) == len(hooks):
            saida.append(grupo)
        elif ficam:
            saida.append(dict(grupo, hooks=ficam))
        # grupo que só tinha hooks da LunderCode: some junto
    return saida


def limpar_hooks(caminho: Path | None = None) -> bool:
    """Tira os hooks da Mochi do settings.json do Claude Code. Devolve True se mudou alguma coisa."""
    caminho = caminho or Path.home() / ".claude" / "settings.json"
    if not caminho.is_file():
        return False
    try:
        dados = json.loads(caminho.read_text("utf-8"))
    except (OSError, ValueError):
        return False   # JSON quebrado: não mexemos
    hooks = dados.get("hooks") if isinstance(dados, dict) else None
    if not isinstance(hooks, dict) or not any(_da_lundercode(json.dumps(v, ensure_ascii=False)) for v in hooks.values()):
        return False
    novos = {}
    for evento, lista in hooks.items():
        if isinstance(lista, list):
            lista = _limpar_lista(lista)
            if not lista:
                continue
        novos[evento] = lista
    novo = dict(dados)
    if novos:
        novo["hooks"] = novos
    else:
        novo.pop("hooks", None)
    shutil.copy2(caminho, caminho.with_name(caminho.name + f".lundercode-backup-{int(time.time())}"))
    tmp = caminho.with_name(caminho.name + ".lundercode-tmp")
    tmp.write_text(json.dumps(novo, indent=2, ensure_ascii=False) + "\n", "utf-8")
    os.replace(tmp, caminho)
    return True


def limpar() -> None:
    """Chamado ao abrir a LunderCode. Nunca falha: se algo der errado, a LunderCode abre do mesmo jeito."""
    try:
        limpar_hooks()
    except (OSError, ValueError, TypeError):
        pass
    try:
        from .config import pasta_dados
        pasta = pasta_dados()
        for nome in ARQUIVOS_ANTIGOS:
            (pasta / nome).unlink(missing_ok=True)
    except OSError:
        pass
