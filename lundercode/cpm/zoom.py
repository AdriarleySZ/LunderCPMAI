"""Zoom multitouch e reenquadramento visual automático para coordenadas CPM."""
import time


from .calibracao import ErroCalibracao, _faixa
from .diagnostico_gestos import capturar_assinatura, validar_mudanca_visual


class ErroZoom(ValueError):
    pass


def _validar_faixa(faixa):
    try:
        x1, y1, x2, y2 = map(float, faixa)
    except (TypeError, ValueError):
        raise ErroZoom("Calibre primeiro a área central da câmera.") from None
    if not (0 <= x1 < x2 <= 1 and 0 <= y1 < y2 <= 1):
        raise ErroZoom("Área de zoom inválida.")
    try:
        _faixa(faixa, "câmera", "camera")
    except ErroCalibracao as e:
        raise ErroZoom(str(e)) from None
    return x1, y1, x2, y2


def gesto_zoom(driver, faixa, caixa, direcao="aproximar", duracao_ms=420):
    """Executa uma pinça real; aproximar afasta os dedos, afastar aproxima."""
    x1, y1, x2, y2 = _validar_faixa(faixa)
    if direcao not in ("aproximar", "afastar"):
        raise ErroZoom("Direção de zoom inválida.")
    if isinstance(duracao_ms, bool) or not isinstance(duracao_ms, int) or not 250 <= duracao_ms <= 1000:
        raise ErroZoom("Duração do zoom deve ficar entre 250 e 1000 ms.")
    try:
        a, b, c, d = map(float, caixa)
    except (TypeError, ValueError):
        raise ErroZoom("A IA não forneceu uma caixa de carroceria válida.") from None
    # Usa somente a interseção da caixa com a área marcada; exige 60% dentro.
    area = max(0, c - a) * max(0, d - b)
    a, b, c, d = max(a, x1), max(b, y1), min(c, x2), min(d, y2)
    if not (a < c and b < d) or (c - a) * (d - b) < area * 0.6:
        raise ErroZoom("A caixa detectada está fora da área calibrada da câmera.")
    cx, cy = (a + c) / 2, (b + d) / 2
    max_span = 2 * min(cx - x1, x2 - cx) * 0.82
    if max_span < 0.06:
        raise ErroZoom("Não há espaço seguro para executar a pinça nessa posição.")
    span_largo = min(max_span, max((c - a) * 0.48, (x2 - x1) * 0.12))
    span_curto = span_largo / 1.6
    if span_curto < 0.025:
        raise ErroZoom("A carroceria está pequena demais para uma pinça precisa.")
    inicio, fim = (span_curto, span_largo) if direcao == "aproximar" else (span_largo, span_curto)
    antes = capturar_assinatura(driver, faixa)
    args = (
        cx - inicio / 2, cy, cx + inicio / 2, cy,
        cx - fim / 2, cy, cx + fim / 2, cy, duracao_ms,
    )
    if not all(0 <= v <= 1 for v in args[:8]):
        raise ErroZoom("A pinça ultrapassaria os limites da tela.")
    if not driver.status().get("cpm_na_frente"):
        raise ErroZoom("O CPM precisa permanecer em primeiro plano.")
    pinch = getattr(driver, "pinch", None)
    if not callable(pinch):
        raise ErroZoom("Esta versão do APK ainda não oferece gesto multitouch de zoom.")
    if not pinch(*args):
        raise ErroZoom("O Android não confirmou a pinça de zoom. Arraste a janela do LunderCode para fora do carro "
                       "e confira se o controle está autorizado.")
    visual = validar_mudanca_visual(driver, faixa, antes)
    if not visual["verificado"] or not visual["mudou"]:
        raise ErroZoom((visual["motivo"] or "O zoom não produziu mudança visual confirmada.") + " Refaça a marcação azul para incluir somente a área do carro e tente novamente.")
    return {"ok": True, "direcao": direcao, "centro": [round(cx, 4), round(cy, 4)],
            "span_inicial": round(inicio, 4), "span_final": round(fim, 4),
            "validacao_visual": visual, "requer_nova_captura": True}


def ajustar_enquadramento(driver, faixa, capturar, analisar, vista_esperada=None,
                           max_ajustes=4, alvo_min=0.23, alvo_max=0.38,
                           dormir=time.sleep):
    """Ajusta zoom, recaptura e reanalisa a lateral após cada pinça."""
    x1, y1, x2, y2 = _validar_faixa(faixa)
    if isinstance(max_ajustes, bool) or not isinstance(max_ajustes, int) or not 1 <= max_ajustes <= 6:
        raise ErroZoom("Número de ajustes deve ficar entre 1 e 6.")
    if not 0 < alvo_min < alvo_max < 0.8:
        raise ErroZoom("Faixa alvo de enquadramento inválida.")
    historico = []
    imagem = capturar()
    visao = analisar(imagem)
    regiao_nome = vista_esperada
    for tentativa in range(max_ajustes + 1):
        if vista_esperada and visao.get("vista") != vista_esperada:
            raise ErroZoom("A câmera não está mostrando a lateral esperada; não vou ajustar coordenadas.")
        if regiao_nome is None:
            regiao_nome = visao.get("vista")
        candidatas = [r for r in visao.get("regioes", [])
                      if r.get("nome") == regiao_nome and r.get("visibilidade") == "visivel"]
        if not candidatas:
            raise ErroZoom("Não consegui localizar a lateral inteira. Reposicione a câmera e tente novamente.")
        regiao = max(candidatas, key=lambda r: r.get("confianca", 0))
        if regiao.get("confianca", 0) < 0.6:
            raise ErroZoom("Confiança baixa na detecção da carroceria; zoom automático cancelado.")
        a, b, c, d = regiao["caixa"]
        ocupacao = ((c - a) * (d - b)) / ((x2 - x1) * (y2 - y1))
        if alvo_min <= ocupacao <= alvo_max:
            return {"ok": True, "ajustes": len(historico), "ocupacao": round(ocupacao, 4),
                    "caixa_carroceria": regiao["caixa"], "vista": visao["vista"],
                    "confianca": regiao["confianca"], "historico": historico,
                    "imagem": imagem, "carroceria": visao}
        if tentativa == max_ajustes:
            break
        direcao = "aproximar" if ocupacao < alvo_min else "afastar"
        gesto = gesto_zoom(driver, faixa, regiao["caixa"], direcao)
        historico.append({"tentativa": tentativa + 1, "ocupacao_antes": round(ocupacao, 4),
                          "direcao": direcao, "gesto": gesto})
        dormir(0.7)
        imagem = capturar()
        visao = analisar(imagem)
    raise ErroZoom("Não foi possível obter o enquadramento-alvo dentro do limite de tentativas. "
                   "Nenhuma coordenada de adesivo foi liberada.")
