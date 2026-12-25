"""Movimento horizontal calibrado da câmera do CPM, separado dos Vinyls."""
from .calibracao import ErroCalibracao, _faixa
from .diagnostico_gestos import capturar_assinatura, validar_mudanca_visual


class ErroCamera(ValueError):
    pass


def mover_camera_lateral(driver, faixa, direcao="esquerda", duracao_ms=650):
    """Arrasta horizontalmente apenas a área calibrada de visualização do carro.

    faixa normalizada [x1,y1,x2,y2] obtida de captura real do editor.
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
    try:
        _faixa(faixa, "câmera", "camera")
    except ErroCalibracao as e:
        raise ErroCamera(str(e)) from None
    if not driver.status().get("cpm_na_frente"):
        raise ErroCamera("O Car Parking precisa estar em primeiro plano.")
    antes = capturar_assinatura(driver, faixa)
    y = (y1+y2)/2
    margem = min(0.05, (x2-x1)*0.15)
    esquerda, direita = x1+margem, x2-margem
    inicio, fim = (direita, esquerda) if direcao == "esquerda" else (esquerda, direita)
    ok = driver.gesto(inicio, y, fim, y, duracao_ms)
    if not ok:
        raise ErroCamera("O Android não confirmou o movimento da câmera; execução interrompida.")
    visual = validar_mudanca_visual(driver, faixa, antes)
    return {"ok": bool(visual["verificado"] and visual["mudou"]), "acao": "mover_camera_lateral",
            "direcao": direcao, "faixa": [x1,y1,x2,y2], "duracao_ms": duracao_ms,
            "validacao_visual": visual}
