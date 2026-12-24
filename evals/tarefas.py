"""Carrega e valida as tarefas de eval.

Cada tarefa é uma pasta em evals/tarefas/<id>/:
  tarefa.json   {"id", "categoria", "objetivo", "comando": [...], "timeout_verificacao_s"}
  base/         projeto inicial que o agente recebe (pode ter testes visíveis)
  verificacao/  testes OCULTOS: só são copiados para o workspace DEPOIS que o agente termina
  solucao/      (opcional) arquivos que resolvem a tarefa; usados só por `validar` e pelo modo `oraculo`
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

RAIZ = Path(__file__).resolve().parent / "tarefas"


@dataclass
class Tarefa:
    id: str
    categoria: str
    objetivo: str
    comando: list[str]
    timeout_verificacao_s: int
    pasta: Path
    extras: dict = field(default_factory=dict)

    @property
    def base(self) -> Path:
        return self.pasta / "base"

    @property
    def verificacao(self) -> Path:
        return self.pasta / "verificacao"

    @property
    def solucao(self) -> Path:
        return self.pasta / "solucao"


def carregar(raiz: Path | None = None, so: list[str] | None = None) -> list[Tarefa]:
    raiz = Path(raiz) if raiz else RAIZ
    tarefas: list[Tarefa] = []
    for p in sorted(raiz.iterdir()) if raiz.is_dir() else []:
        arq = p / "tarefa.json"
        if not arq.is_file():
            continue
        d = json.loads(arq.read_text(encoding="utf-8"))
        t = Tarefa(id=str(d["id"]), categoria=str(d.get("categoria", "geral")), objetivo=str(d["objetivo"]),
                   comando=[str(x) for x in d["comando"]],
                   timeout_verificacao_s=int(d.get("timeout_verificacao_s", 60)), pasta=p)
        if so and t.id not in so:
            continue
        tarefas.append(t)
    ids = [t.id for t in tarefas]
    if len(ids) != len(set(ids)):
        raise ValueError("há tarefas com o mesmo id")
    return tarefas
