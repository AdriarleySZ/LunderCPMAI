"""Navegação horizontal segura pelo catálogo inferior de Vinyls do CPM."""

from .diagnostico_gestos import capturar_assinatura, validar_mudanca_visual


class ErroVinyls(ValueError):
    pass


def deslizar_catalogo(driver, faixa, direcao="esquerda", duracao_ms=420):
    """Desliza somente dentro da faixa calibrada do catálogo.

    faixa: [x1, y1, x2, y2] normalizada (0..1), obtida de uma captura real.
    esquerda: move o dedo da direita para a esquerda para revelar itens seguintes.
    direita: move o dedo da esquerda para a direita para voltar.
    """
    if direcao not in ("esquerda", "direita"):
        raise ErroVinyls("Direção deve ser 'esquerda' ou 'direita'.")
    if isinstance(duracao_ms, bool) or not isinstance(duracao_ms, int) or not 180 <= duracao_ms <= 900:
        raise ErroVinyls("Duração do deslize deve ficar entre 180 e 900 ms.")
    try:
        x1, y1, x2, y2 = [float(v) for v in faixa]
    except (TypeError, ValueError):
        raise ErroVinyls("Calibre a faixa inferior do catálogo de Vinyls.") from None
    if not (0 <= x1 < x2 <= 1 and 0 <= y1 < y2 <= 1):
        raise ErroVinyls("Faixa calibrada inválida.")
    # O catálogo deve estar na região inferior; isso evita arrastar a câmera/carro.
    if y1 < 0.55 or y2 > 0.98 or x2 - x1 < 0.30 or y2 - y1 > 0.30:
        raise ErroVinyls("A faixa precisa corresponder somente ao catálogo inferior de Vinyls.")
    antes = capturar_assinatura(driver, faixa)
    y = (y1 + y2) / 2
    margem = min(0.04, (x2 - x1) * 0.12)
    esquerda, direita = x1 + margem, x2 - margem
    inicio, fim = (direita, esquerda) if direcao == "esquerda" else (esquerda, direita)
    if not driver.status().get("cpm_na_frente"):
        raise ErroVinyls("O Car Parking precisa estar em primeiro plano.")
    ok = driver.gesto(inicio, y, fim, y, duracao_ms)
    if not ok:
        raise ErroVinyls("O Android não confirmou o deslize; a execução foi interrompida.")
    visual = validar_mudanca_visual(driver, faixa, antes)
    return {"ok": bool(visual["verificado"] and visual["mudou"]), "acao": "deslizar_catalogo_vinyls",
            "direcao": direcao, "faixa": [x1, y1, x2, y2], "duracao_ms": duracao_ms,
            "validacao_visual": visual}
