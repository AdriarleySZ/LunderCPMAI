"""Adaptadores: cada modo recebe a mesma tarefa e devolve só fatos (estado final, tempo, erro).

Modos:
  unico           1 agente (papel "implementacao"), sem revisão
  unico_revisor   o mesmo + 1 revisor independente (papel "seguranca"; opcional outro modelo)
  empresa         hierarquia completa do Modo Empresa
  oraculo         copia a solução de referência (só para validar o próprio eval, não gasta IA)
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

from .tarefas import Tarefa
from .verificar import copiar_arvore

TERMINAIS_LAB = {"concluido", "falhou", "cancelado"}
TERMINAIS_EMPRESA = {"concluido", "rejeitado", "cancelado", "interrompido", "falhou", "bloqueado", "erro"}
INSTRUCAO_REVISOR = (
    "Revise o trabalho que JÁ está nesta pasta. Releia o pedido original abaixo, rode os testes que existirem, "
    "procure casos de borda que o autor possa ter esquecido e CORRIJA o que estiver errado. "
    "Não reescreva o que já funciona.\n\nPedido original:\n"
)


@dataclass
class Contexto:
    app: object            # lundercode.servidor.Aplicativo (None no modo oráculo)
    tarefa: Tarefa
    ws: Path
    timeout_s: float
    auto_permissao: bool = False
    modelo_revisor: str = ""


def _esperar(estado, terminais: set[str], timeout_s: float, ao_tempo, ao_ciclo=None, tick: float = 2.0):
    fim = time.time() + timeout_s
    while time.time() < fim:
        if ao_ciclo:
            ao_ciclo()
        atual = estado()
        if atual in terminais:
            return atual, False
        time.sleep(tick)
    ao_tempo()
    return estado(), True


def _modelo_padrao(app) -> str:
    cfg = getattr(app, "cfg", None)
    return str(cfg.get("programador_modelo", "") or "") if cfg is not None else ""


def _rodar_lab(ctx: Contexto, objetivo: str, papeis: list[str], modelos: dict | None = None) -> dict:
    orq = ctx.app.orquestrador
    orq.auto_permissao = bool(ctx.auto_permissao)
    t = orq.iniciar(objetivo, papeis=papeis, pasta=ctx.ws, modo="individual", modelos=modelos)
    tid = t["id"]
    travou = {"permissao": False}

    def estado() -> str:
        d = orq.obter(tid)
        return d["estado"] if d else "desconhecido"

    def ciclo() -> None:
        pend = (orq.obter(tid) or {}).get("permissoes", [])
        travou["permissao"] = bool(pend)
        if ctx.auto_permissao:       # opt-in explícito: só vale dentro do workspace descartável do eval
            for p in pend:
                orq.responder_permissao(tid, p["id"], "once")

    final, estourou = _esperar(estado, TERMINAIS_LAB, ctx.timeout_s, lambda: orq.parar(tid), ciclo)
    d = orq.obter(tid) or {}
    modelos = [p.get("modelo") for p in d.get("papeis", []) if p.get("modelo")]
    return {"estado_sistema": final, "timeout": estourou, "erro": d.get("erro", ""),
            "travou_em_permissao": travou["permissao"] and estourou,
            "modelo": (modelos[-1] if modelos else _modelo_padrao(ctx.app)),
            "custo": d.get("custo"), "chamadas": d.get("chamadas", 0)}


def unico(ctx: Contexto) -> dict:
    return _rodar_lab(ctx, ctx.tarefa.objetivo, ["implementacao"])


def unico_revisor(ctx: Contexto) -> dict:
    t0 = time.time()
    r1 = _rodar_lab(ctx, ctx.tarefa.objetivo, ["implementacao"])
    if r1["timeout"] or r1["estado_sistema"] != "concluido":
        return {**r1, "revisor": "nao_rodou"}
    restante = max(60.0, ctx.timeout_s - (time.time() - t0))
    modelos = {"seguranca": ctx.modelo_revisor} if ctx.modelo_revisor else None
    ctx2 = Contexto(**{**ctx.__dict__, "timeout_s": restante})
    r2 = _rodar_lab(ctx2, INSTRUCAO_REVISOR + ctx.tarefa.objetivo, ["seguranca"], modelos)
    custos = [x for x in (r1.get("custo"), r2.get("custo")) if x is not None]
    return {**r2, "revisor": r2["estado_sistema"], "timeout": r1["timeout"] or r2["timeout"],
            "modelo": r1.get("modelo", ""), "custo": round(sum(custos), 6) if custos else None}


def empresa(ctx: Contexto) -> dict:
    emp = ctx.app.empresa
    emp.iniciar(ctx.tarefa.objetivo, pasta=ctx.ws)

    def estado() -> str:
        p = emp.resumo().get("projeto") or {}
        return str(p.get("estado") or "desconhecido")

    final, estourou = _esperar(estado, TERMINAIS_EMPRESA, ctx.timeout_s, emp.parar, tick=3.0)
    p = emp.resumo().get("projeto") or {}
    return {"estado_sistema": final, "timeout": estourou, "erro": str(p.get("erro") or ""),
            "modelo": "empresa", "custo": None}


def oraculo(ctx: Contexto) -> dict:
    copiar_arvore(ctx.tarefa.solucao, ctx.ws)
    return {"estado_sistema": "concluido", "timeout": False, "erro": ""}


ADAPTADORES = {"unico": unico, "unico_revisor": unico_revisor, "empresa": empresa, "oraculo": oraculo}


def criar_app(pasta_web: Path):
    """Aplicativo completo, sem servidor HTTP. Usa o LunderCode Core e a configuração 9Router."""
    from lundercode.servidor import Aplicativo
    app = Aplicativo(Path(pasta_web))
    d = app.orquestrador.cliente.saude()
    if not d.get("ok"):
        raise RuntimeError("LunderCode Core indisponível: configure e inicie o 9Router antes dos evals.")
    app.orquestrador.garantir_escuta()
    return app
