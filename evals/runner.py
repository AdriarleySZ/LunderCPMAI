"""Executa tarefas × modos × repetições e grava um JSONL (uma linha por execução)."""
from __future__ import annotations

import json
import shutil
import time
import uuid
from pathlib import Path

from . import modos as modos_mod
from .tarefas import Tarefa
from .verificar import preparar, verificar


def executar_um(app, tarefa: Tarefa, modo: str, rep: int, raiz_ws: Path, timeout_s: float,
                auto_permissao: bool = False, modelo_revisor: str = "", manter_ws: bool = False) -> dict:
    run_id = uuid.uuid4().hex[:8]
    ws = preparar(tarefa, raiz_ws / f"{tarefa.id}-{modo}-{rep}-{run_id}")
    ctx = modos_mod.Contexto(app=app, tarefa=tarefa, ws=ws, timeout_s=timeout_s,
                             auto_permissao=auto_permissao, modelo_revisor=modelo_revisor)
    t0 = time.time()
    try:
        info = modos_mod.ADAPTADORES[modo](ctx)
    except Exception as e:  # o eval nunca morre por causa de uma execução
        info = {"estado_sistema": "erro_do_eval", "timeout": False, "erro": f"{type(e).__name__}: {e}"[:300]}
    tempo = round(time.time() - t0, 1)
    ver = verificar(tarefa, ws)
    if not manter_ws:
        shutil.rmtree(ws, ignore_errors=True)
    _alimentar_metricas(app, tarefa, modo, ver["ok"], tempo, info)
    return {
        "run_id": run_id, "ts": int(time.time()), "tarefa": tarefa.id, "categoria": tarefa.categoria,
        "modo": modo, "rep": rep, "ok": ver["ok"], "tempo_s": tempo,
        "estado_sistema": info.get("estado_sistema", ""), "timeout": bool(info.get("timeout")),
        "travou_em_permissao": bool(info.get("travou_em_permissao")),
        "erro": str(info.get("erro", ""))[:300], "saida_verificacao": ver["saida"][-600:],
        "custo": info.get("custo"), "modelo": info.get("modelo", ""),
    }


CATEGORIA_ROTEADOR = {"bugfix": "bug", "feature": "feature", "design": "arquitetura", "refactor": "arquitetura", "perf": "feature",
                      "teste": "testes", "testes": "testes", "seguranca": "seguranca", "edicao": "edicao"}


def _alimentar_metricas(app, tarefa: Tarefa, modo: str, ok: bool, tempo: float, info: dict) -> None:
    """O resultado dos testes OCULTOS é o dado mais confiável que existe: vai para o roteador escolher modelos.

    Só vale para modos de agente (não o oráculo) e quando o modelo é conhecido. Origem "eval" separa de uso real."""
    metricas = getattr(getattr(app, "orquestrador", None), "metricas", None)
    modelo = str(info.get("modelo") or "")
    if metricas is None or not modelo or modo == "oraculo":
        return
    try:
        metricas.registrar(f"eval-{tarefa.id}", modo, CATEGORIA_ROTEADOR.get(tarefa.categoria, "feature"), modelo, ok, tempo,
                           info.get("custo"), forca="forte", origem="eval")
    except Exception:
        pass


def rodar(app, tarefas: list[Tarefa], modos: list[str], repeticoes: int, saida: Path, raiz_ws: Path,
          timeout_s: float = 900, auto_permissao: bool = False, modelo_revisor: str = "",
          log=print) -> list[dict]:
    desconhecidos = [m for m in modos if m not in modos_mod.ADAPTADORES]
    if desconhecidos:
        raise ValueError(f"modo(s) desconhecido(s): {', '.join(desconhecidos)}")
    saida.parent.mkdir(parents=True, exist_ok=True)
    resultados: list[dict] = []
    # ordem intercalada (rep → tarefa → modo): se a API degradar no meio, não pune um modo só
    for rep in range(1, repeticoes + 1):
        for t in tarefas:
            for m in modos:
                r = executar_um(app, t, m, rep, raiz_ws, timeout_s, auto_permissao, modelo_revisor)
                resultados.append(r)
                with open(saida, "a", encoding="utf-8") as f:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
                log(f"[{rep}/{repeticoes}] {t.id:<18} {m:<14} {'PASSOU' if r['ok'] else 'FALHOU':<7} "
                    f"{r['tempo_s']:>6}s  sistema={r['estado_sistema']}")
    return resultados


def validar(tarefas: list[Tarefa], raiz_ws: Path) -> list[str]:
    """Uma tarefa só é justa se a base FALHA nos testes ocultos e a solução de referência PASSA."""
    problemas: list[str] = []
    if not tarefas:
        return ["nenhuma tarefa encontrada (validar não pode passar no vazio)"]
    for t in tarefas:
        if not t.verificacao.is_dir() or not any(t.verificacao.iterdir()):
            problemas.append(f"{t.id}: sem testes ocultos (verificacao/)")
            continue
        ws = preparar(t, raiz_ws / f"validar-{t.id}-base")
        if verificar(t, ws)["ok"]:
            problemas.append(f"{t.id}: a base já passa nos testes ocultos (tarefa não mede nada)")
        shutil.rmtree(ws, ignore_errors=True)
        if not t.solucao.is_dir():
            problemas.append(f"{t.id}: sem solucao/ de referência (não dá para provar que é resolvível)")
            continue
        ws = preparar(t, raiz_ws / f"validar-{t.id}-sol")
        modos_mod.oraculo(modos_mod.Contexto(app=None, tarefa=t, ws=ws, timeout_s=1))
        v = verificar(t, ws)
        if not v["ok"]:
            problemas.append(f"{t.id}: a solução de referência NÃO passa ({v['saida'][-200:].strip()})")
        shutil.rmtree(ws, ignore_errors=True)
    return problemas
