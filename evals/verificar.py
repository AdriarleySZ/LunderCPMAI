"""Roda a verificação OCULTA no workspace. O juiz é o ambiente (testes), não outro LLM."""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

from lundercode import juiz, seguranca

from .tarefas import Tarefa


def copiar_arvore(origem: Path, destino: Path) -> None:
    if not origem.is_dir():
        return
    for item in origem.rglob("*"):
        rel = item.relative_to(origem)
        if "__pycache__" in rel.parts:
            continue
        alvo = destino / rel
        if item.is_dir():
            alvo.mkdir(parents=True, exist_ok=True)
        else:
            alvo.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, alvo)


def preparar(tarefa: Tarefa, destino: Path) -> Path:
    if destino.exists():
        shutil.rmtree(destino)
    destino.mkdir(parents=True)
    copiar_arvore(tarefa.base, destino)
    return destino


def verificar(tarefa: Tarefa, ws: Path) -> dict:
    """Copia os testes ocultos por cima do workspace e roda o comando da tarefa."""
    copiar_arvore(tarefa.verificacao, ws)
    prog, *args = tarefa.comando
    if prog == "python":
        prog = sys.executable
    env_py, pasta_pyc = juiz.prefixo_sem_cache_velho()      # sem .pyc velho: o teste oculto roda o código de agora
    try:
        r = seguranca.executar_seguro(prog, args, ws, timeout=tarefa.timeout_verificacao_s, limite_saida=20000,
                                      extras=Path(sys.executable).name, env_extra=env_py)
    finally:
        shutil.rmtree(pasta_pyc, ignore_errors=True)
    return {"ok": bool(r["ok"]), "saida": (r["saida"] or "")[-1500:], "erro": r["erro"]}
