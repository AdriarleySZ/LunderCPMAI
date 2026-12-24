"""Resumos de textos e sessões longas, sem depender de LLM (com gancho opcional para um).

`resumir_extrativo` mantém o início, o fim (onde costuma estar a conclusão) e as linhas com sinais úteis
(decisões, erros, arquivos, próximos passos). Truncar o texto no meio perde exatamente o que importa.
"""
from __future__ import annotations

import re

_SINAIS = re.compile(r"(decid|conclu|erro|falh|corrig|criei|alterei|adicionei|removi|resolvi|pendente|próximo|proximo|"
                     r"todo|atenção|atencao|risco|não funcion|passou|reprovad|aprovad|\.py\b|\.js\b|\.ts\b|\.md\b|\.json\b)", re.I)


def resumir_extrativo(texto: str, limite: int = 1200) -> str:
    texto = str(texto or "").strip()
    if len(texto) <= limite:
        return texto
    linhas = [l.rstrip() for l in texto.splitlines() if l.strip()]
    if not linhas:
        return texto[:limite]
    reserva_fim = max(200, limite // 3)
    cabeca = linhas[0][:max(120, limite // 4)]
    cauda: list[str] = []
    gasto = 0
    for l in reversed(linhas[1:]):
        if gasto + len(l) > reserva_fim:
            break
        cauda.insert(0, l)
        gasto += len(l) + 1
    meio_candidato = [l for l in linhas[1:len(linhas) - len(cauda)] if _SINAIS.search(l)]
    restante = limite - len(cabeca) - gasto - 20
    meio: list[str] = []
    for l in meio_candidato:
        if restante - len(l) < 0:
            break
        meio.append(l)
        restante -= len(l) + 1
    corte = len(linhas) - 1 - len(cauda) - len(meio)
    partes = [cabeca] + meio + ([f"[… {corte} linhas omitidas …]"] if corte > 0 else []) + cauda
    return "\n".join(partes)[:limite + 40]


def compactar_historico(mensagens: list[dict], max_chars: int = 12000, manter_ultimas: int = 6,
                        resumidor=None) -> list[dict]:
    """Mantém as últimas N mensagens e troca as anteriores por UM resumo.

    `mensagens`: [{"papel": "user"|"assistant", "texto": "..."}]. `resumidor(texto) -> str` é opcional (um LLM);
    sem ele usa o resumo extrativo. Só compacta quando passa de `max_chars`.
    """
    total = sum(len(m.get("texto", "")) for m in mensagens)
    if total <= max_chars or len(mensagens) <= manter_ultimas:
        return list(mensagens)
    antigas, recentes = mensagens[:-manter_ultimas], mensagens[-manter_ultimas:]
    bruto = "\n".join(f"{m.get('papel', '?')}: {m.get('texto', '')}" for m in antigas)
    alvo = max(800, max_chars // 4)
    resumo = ""
    if resumidor is not None:
        try:
            resumo = str(resumidor(bruto[:60000]) or "").strip()
        except Exception:
            resumo = ""
    if not resumo:
        resumo = resumir_extrativo(bruto, alvo)
    return [{"papel": "system", "texto": f"[resumo de {len(antigas)} mensagens anteriores]\n{resumo[:alvo * 2]}"}] + recentes
