"""Movimento calibrado da câmera do CPM, separado dos gestos de Vinyls."""

class ErroCamera(ValueError):
    pass


def mover_camera_lateral(driver, faixa, direcao="esquerda", duracao_ms=650):
    """Arrasta apenas a área calibrada de visualização do carro.

    faixa normalizada [x1,y1,x2,y2] deve ser obtida de captura real do CPM.
    O sentido visual da rotação precisa ser confirmado no aparelho.
    """
    if direcao not in ("esquerda", "direita"):
        raise ErroCamera("Direção inválida para movimento da câmera.")
    if isinstance(duracao_ms, bool) or not isinstance(duracao_ms, int) or not 250 <= duracao_ms <= 1200:
        raise ErroCamera("Duração do movimento deve ficar entre 250 e 1200 ms.")
    try:
        x1, y1, x2, y2 = map(float, faixa)
    except (TypeError, ValueError):
        raise ErroCamera("Calibre a área de visualização do carro.") from None
    if not (0 <= x1 < x2 <= 1 and 0 <= y1 < y2 <= 1):
        raise ErroCamera("Área de câmera inválida.")
    # A área de câmera precisa ficar acima do catálogo de Vinyls.
    if y1 < 0.12 or y2 > 0.78 or x2 - x1 < 0.30 or y2 - y1 < 0.18:
        raise ErroCamera("A faixa precisa ficar na área central do carro, fora do catálogo inferior.")
    if not driver.status().get("cpm_na_frente"):
        raise ErroCamera("O Car Parking precisa estar em primeiro plano.")
    x = (x1 + x2) / 2
    margem = min(0.05, (y2 - y1) * 0.15)
    topo, base = y1 + margem, y2 - margem
    inicio, fim = (base, topo) if direcao == "esquerda" else (topo, base)
    ok = driver.gesto(x, inicio, x, fim, duracao_ms)
    if not ok:
        raise ErroCamera("O Android não confirmou o movimento da câmera; execução interrompida.")
    return {"ok": True, "acao": "mover_camera_lateral", "direcao": direcao,
            "faixa": [x1, y1, x2, y2], "duracao_ms": duracao_ms,
            "requer_confirmacao_visual": True}
