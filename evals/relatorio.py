"""Relatório: taxa de sucesso com intervalo de confiança, custo de tempo e comparação pareada entre modos."""
from __future__ import annotations

import json
import math
import statistics
from collections import defaultdict
from pathlib import Path


def ler(arquivo: Path) -> list[dict]:
    linhas = []
    for l in Path(arquivo).read_text(encoding="utf-8").splitlines():
        l = l.strip()
        if l:
            try:
                linhas.append(json.loads(l))
            except ValueError:
                continue
    return linhas


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Intervalo de confiança de 95% para uma proporção (bom com amostras pequenas)."""
    if n == 0:
        return 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    centro = (p + z * z / (2 * n)) / d
    meia = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, centro - meia), min(1.0, centro + meia)


def _pct(x: float) -> str:
    return f"{100 * x:.0f}%"


def resumo_por_modo(linhas: list[dict]) -> dict[str, dict]:
    por: dict[str, list[dict]] = defaultdict(list)
    for r in linhas:
        por[r["modo"]].append(r)
    saida = {}
    for modo, rs in por.items():
        n, k = len(rs), sum(1 for r in rs if r["ok"])
        disse_ok = [r for r in rs if r.get("estado_sistema") == "concluido"]
        falso_ok = [r for r in disse_ok if not r["ok"]]
        tempos = [r["tempo_s"] for r in rs]
        custos = [r["custo"] for r in rs if isinstance(r.get("custo"), (int, float))]
        lo, hi = wilson(k, n)
        saida[modo] = {
            "n": n, "ok": k, "taxa": k / n if n else 0.0, "ic": (lo, hi),
            "falso_concluido": (len(falso_ok), len(disse_ok)),
            "tempo_mediano": statistics.median(tempos) if tempos else 0.0,
            "timeouts": sum(1 for r in rs if r.get("timeout")),
            "permissao": sum(1 for r in rs if r.get("travou_em_permissao")),
            "custo_medio": (sum(custos) / len(custos)) if custos else None,
            "custo_por_acerto": (sum(custos) / k) if custos and k else None,
        }
    return saida


def _taxa_por_tarefa(linhas: list[dict], modo: str) -> dict[str, float]:
    acc: dict[str, list[bool]] = defaultdict(list)
    for r in linhas:
        if r["modo"] == modo:
            acc[r["tarefa"]].append(bool(r["ok"]))
    return {t: sum(v) / len(v) for t, v in acc.items()}


def comparar(linhas: list[dict], base: str, outro: str) -> dict:
    a, b = _taxa_por_tarefa(linhas, base), _taxa_por_tarefa(linhas, outro)
    comuns = sorted(set(a) & set(b))
    v = sum(1 for t in comuns if b[t] > a[t])
    d = sum(1 for t in comuns if b[t] < a[t])
    return {"tarefas": len(comuns), "vitorias": v, "derrotas": d, "empates": len(comuns) - v - d}


def veredito(resumo: dict, base: str, outro: str) -> str:
    if base not in resumo or outro not in resumo:
        return "dados insuficientes"
    (alo, ahi), (blo, bhi) = resumo[base]["ic"], resumo[outro]["ic"]
    dif = resumo[outro]["taxa"] - resumo[base]["taxa"]
    if blo > ahi:
        return f"{outro} é MELHOR que {base} (+{_pct(dif)}, intervalos não se sobrepõem)"
    if bhi < alo:
        return f"{outro} é PIOR que {base} ({_pct(dif)}, intervalos não se sobrepõem)"
    return (f"INCONCLUSIVO ({_pct(dif)} de diferença, mas os intervalos se sobrepõem): "
            "rode mais tarefas ou repetições antes de decidir")


def relatorio_md(linhas: list[dict], base: str = "unico") -> str:
    if not linhas:
        return "Sem resultados."
    res = resumo_por_modo(linhas)
    out = ["# Relatório de evals", "",
           f"{len(linhas)} execuções, {len({r['tarefa'] for r in linhas})} tarefas, {len(res)} modos.", "",
           "| Modo | Execuções | Sucesso (IC 95%) | \"Concluído\" mas falhou | Tempo mediano | Timeouts | Custo/acerto |",
           "|---|---|---|---|---|---|---|"]
    for modo, s in sorted(res.items(), key=lambda kv: -kv[1]["taxa"]):
        fc, dc = s["falso_concluido"]
        custo = f"{s['custo_por_acerto']:.2f}" if s["custo_por_acerto"] is not None else "n/d"
        out.append(f"| {modo} | {s['n']} | {_pct(s['taxa'])} ({_pct(s['ic'][0])}–{_pct(s['ic'][1])}) | "
                   f"{fc}/{dc} | {s['tempo_mediano']:.0f}s | {s['timeouts']} | {custo} |")
    if any(s["permissao"] for s in res.values()):
        out += ["", "> Atenção: execuções travaram esperando permissão. Use `--auto-permissao` (só em workspace "
                    "descartável) ou conte isso como falha de autonomia."]
    if base in res:
        out += ["", f"## Comparação com `{base}`", ""]
        for modo in res:
            if modo == base:
                continue
            c = comparar(linhas, base, modo)
            out.append(f"- **{modo}**: {c['vitorias']} tarefas melhores, {c['derrotas']} piores, "
                       f"{c['empates']} iguais. {veredito(res, base, modo)}")
    tarefas = sorted({r["tarefa"] for r in linhas})
    out += ["", "## Por tarefa (acertos/execuções)", "", "| Tarefa | " + " | ".join(res) + " |",
            "|---|" + "---|" * len(res)]
    for t in tarefas:
        cel = []
        for modo in res:
            rs = [r for r in linhas if r["tarefa"] == t and r["modo"] == modo]
            cel.append(f"{sum(1 for r in rs if r['ok'])}/{len(rs)}" if rs else "-")
        out.append(f"| {t} | " + " | ".join(cel) + " |")
    return "\n".join(out) + "\n"
