"""Uso:
  python -m evals validar
  python -m evals rodar --modos unico,unico_revisor,empresa --repeticoes 3
  python -m evals relatorio evals/resultados/ULTIMO.jsonl --base unico
  python -m evals chat --modelo gemini-3.8-flash
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

RAIZ_PROJETO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ_PROJETO))

from . import relatorio, runner, tarefas as tarefas_mod  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="evals")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("validar", help="confere se cada tarefa é justa (base falha, solução passa)")
    sub.add_parser("listar", help="inventário das tarefas por categoria")
    r = sub.add_parser("rodar", help="executa tarefas × modos × repetições")
    r.add_argument("--modos", default="unico,unico_revisor,empresa")
    r.add_argument("--tarefas", default="", help="ids separados por vírgula (vazio = todas)")
    r.add_argument("--repeticoes", type=int, default=3)
    r.add_argument("--timeout", type=float, default=900)
    r.add_argument("--auto-permissao", action="store_true",
                   help="aprova (uma vez) pedidos de autorização do LunderCode Core; use SÓ no workspace descartável do eval")
    r.add_argument("--modelo-revisor", default="", help="modelo diferente para o revisor (recomendado)")
    r.add_argument("--saida", default="")
    c = sub.add_parser("chat", help="qualidade do chat com perguntas fixas (usa o modelo real da sua configuração)")
    c.add_argument("--modelo", default="", help="id do modelo (vazio = automático)")
    c.add_argument("--repeticoes", type=int, default=1)
    p = sub.add_parser("relatorio")
    p.add_argument("arquivo")
    p.add_argument("--base", default="unico")
    a = ap.parse_args(argv)

    pasta_ws = RAIZ_PROJETO / "evals" / "_ws"
    if a.cmd == "listar":
        por: dict[str, list[str]] = {}
        for t in tarefas_mod.carregar():
            por.setdefault(t.categoria, []).append(t.id)
        for cat in sorted(por):
            print(f"{cat} ({len(por[cat])}): {', '.join(por[cat])}")
        print(f"total: {sum(len(v) for v in por.values())} tarefas")
        return 0
    if a.cmd == "validar":
        probs = runner.validar(tarefas_mod.carregar(), pasta_ws)
        for x in probs:
            print("PROBLEMA:", x)
        print("todas as tarefas são válidas" if not probs else f"{len(probs)} problema(s)")
        return 1 if probs else 0
    if a.cmd == "chat":
        import threading
        from . import chat as chat_mod
        from lundercode.servidor import Aplicativo, criar_servidor
        app = Aplicativo(RAIZ_PROJETO / "web")      # sem exigir o Core: o eval do chat usa o modelo que você escolher
        srv = criar_servidor(app, 0)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            res = chat_mod.rodar_chat(f"http://127.0.0.1:{srv.server_address[1]}", app.token, a.modelo, a.repeticoes)
        finally:
            srv.shutdown(); srv.server_close()
        print(chat_mod.relatorio_chat(res))
        return 0 if all(r.ok for r in res) else 1
    if a.cmd == "relatorio":
        print(relatorio.relatorio_md(relatorio.ler(Path(a.arquivo)), a.base))
        return 0

    modos = [m.strip() for m in a.modos.split(",") if m.strip()]
    ts = tarefas_mod.carregar(so=[x.strip() for x in a.tarefas.split(",") if x.strip()] or None)
    if not ts:
        print("nenhuma tarefa encontrada")
        return 2
    probs = runner.validar(ts, pasta_ws)
    if probs:
        print("Tarefas inválidas (rode `validar`):\n  " + "\n  ".join(probs))
        return 2
    app = None
    if modos != ["oraculo"]:
        from .modos import criar_app
        app = criar_app(RAIZ_PROJETO / "web")
    saida = Path(a.saida) if a.saida else RAIZ_PROJETO / "evals" / "resultados" / f"{time.strftime('%Y%m%d-%H%M%S')}.jsonl"
    res = runner.rodar(app, ts, modos, a.repeticoes, saida, pasta_ws, a.timeout, a.auto_permissao, a.modelo_revisor)
    print("\n" + relatorio.relatorio_md(res, modos[0]))
    print(f"Resultados em {saida}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
