"""Adapta o plot ao carro da imagem enviada, qualquer que seja o modelo.

As caixas não são inventadas: vêm da análise da carroceria na própria imagem.
"""
from __future__ import annotations

from copy import deepcopy

REGIOES = {
    "lateral_esquerda", "lateral_direita", "capo", "teto", "porta_malas",
    "para_choque_dianteiro", "para_choque_traseiro",
}
OPOSTA = {"lateral_esquerda": "lateral_direita", "lateral_direita": "lateral_esquerda"}
DO_LADO = {"left": "lateral_esquerda", "right": "lateral_direita",
           "hood": "capo", "roof": "teto", "rear": "porta_malas"}


class ErroAdaptacao(ValueError):
    """Não há geometria suficiente para adaptar com segurança."""


def _caixas(carroceria):
    achadas = {}
    # as inteiras por último, para terem prioridade sobre as parciais
    for item in sorted(carroceria.get("regioes", []), key=lambda r: r.get("visibilidade") == "visivel"):
        try:
            x1, y1, x2, y2 = map(float, item["caixa"])
        except (KeyError, TypeError, ValueError):
            continue
        if (item.get("nome") in REGIOES and item.get("visibilidade") in ("visivel", "parcial")
                and 0 <= x1 < x2 <= 1 and 0 <= y1 < y2 <= 1):
            achadas[item["nome"]] = (x1, y1, x2, y2, item["visibilidade"])
    return achadas


def _pelas_rodas(referencia, carroceria):
    """Usa as duas rodas como régua: vale para carros de formatos diferentes e virados ao contrário.

    Devolve None quando faltam rodas, tamanhos de imagem ou caixas dos elementos.
    """
    try:
        originais = [e for e in referencia["elements"] if not str(e.get("id", "")).endswith("_lado_oposto")]
        caixas = [e["image_box"] for e in originais]
        lados = []
        for d in (referencia, carroceria):
            w, h = d["source"]["width"], d["source"]["height"]
            (fx, fy), (tx, ty) = ([p[0] * w, p[1] * h] for p in (d["rodas"]["dianteira"], d["rodas"]["traseira"]))
            lados.append((w, h, tx, (fy + ty) / 2, fx - tx))
    except (KeyError, TypeError):
        return None
    (ow, oh, ox, oy, oeixo), (dw, dh, dx, dy, deixo) = lados
    if not originais or not oeixo or not deixo:
        return None
    escala = abs(deixo / oeixo)
    espelhado = (oeixo > 0) != (deixo > 0)
    novos, omitidas = [], []
    for elemento, (x1, y1, x2, y2) in zip(deepcopy(originais), caixas):
        u = ((x1 + x2) / 2 * ow - ox) / oeixo
        v = ((y1 + y2) / 2 * oh - oy) / abs(oeixo)
        x, y = (dx + u * deixo) / dw, (dy + v * abs(deixo)) / dh
        w, h = (x2 - x1) * ow * escala / dw, (y2 - y1) * oh * escala / dh
        if x - w / 2 < 0 or x + w / 2 > 1 or y - h / 2 < 0 or y + h / 2 > 1:
            omitidas.append(elemento.get("id", "?"))
            continue
        elemento["position"] = {"x": round(x, 6), "y": round(y, 6)}
        elemento["size"] = {"w": round(w, 6), "h": round(h, 6)}
        if espelhado:
            elemento["rotation"] = (360 - float(elemento.get("rotation", 0))) % 360
        if elemento.get("region") in OPOSTA and carroceria.get("vista") in OPOSTA:
            elemento["region"] = carroceria["vista"]
        novos.append(elemento)
    return (novos, omitidas) if novos else None


def adaptar_plot(referencia, carroceria):
    """Reposiciona as camadas nas partes visíveis do carro da imagem."""
    # readaptar sempre parte do plot original, nunca de coordenadas já convertidas
    if isinstance(referencia, dict) and "adaptation" in referencia:
        referencia = referencia["adaptation"]["source"]
    elementos = referencia.get("elements") if isinstance(referencia, dict) else None
    if not isinstance(elementos, list) or not elementos:
        raise ErroAdaptacao("A referência não contém camadas.")
    exato = _pelas_rodas(referencia, carroceria)
    if exato:
        return _resultado(referencia, *exato, ["Encaixe calculado pelas rodas. Confira na prévia."])
    regioes = _caixas(carroceria) if isinstance(carroceria, dict) else {}
    if not regioes:
        raise ErroAdaptacao("Não encontrei o carro nessa imagem. Envie uma foto nítida, de lado, "
                            "com o carro inteiro.")

    def regiao_de(e):
        return e.get("region") if e.get("region") in REGIOES else DO_LADO.get(referencia.get("vehicle_side"))

    tem_camadas_do_lado = {regiao_de(e) for e in elementos} & set(regioes)
    saida = deepcopy(referencia)
    novos, omitidas, parciais = [], [], False
    for elemento in saida["elements"]:
        regiao = regiao_de(elemento)
        x, y = float(elemento["position"]["x"]), float(elemento["position"]["y"])
        # a foto mostra só o outro lado: espelha a posição (textos continuam legíveis)
        if regiao not in regioes and OPOSTA.get(regiao) in regioes and OPOSTA[regiao] not in tem_camadas_do_lado:
            regiao, x = OPOSTA[regiao], 1 - x
            elemento["rotation"] = (360 - float(elemento.get("rotation", 0))) % 360
        if regiao not in regioes:
            omitidas.append(elemento.get("id", "?"))
            continue
        x1, y1, x2, y2, visibilidade = regioes[regiao]
        parciais = parciais or visibilidade == "parcial"
        w, h = float(elemento["size"]["w"]), float(elemento["size"]["h"])
        elemento["position"] = {"x": round(x1 + x * (x2 - x1), 6), "y": round(y1 + y * (y2 - y1), 6)}
        elemento["size"] = {"w": round(min(1, w * (x2 - x1)), 6), "h": round(min(1, h * (y2 - y1)), 6)}
        elemento["region"] = elemento["adapted_region"] = regiao
        novos.append(elemento)
    if not novos:
        raise ErroAdaptacao("Nenhuma camada do plot cabe na parte do carro que aparece nessa imagem.")
    avisos = ["Não identifiquei as rodas nas duas imagens: o encaixe é só aproximado."]
    if omitidas:
        avisos.append(f"{len(omitidas)} camada(s) ficaram de fora porque a parte do carro não aparece na foto.")
    if parciais:
        avisos.append("Parte do carro aparece cortada; o encaixe pode ficar impreciso.")
    return _resultado(referencia, novos, omitidas, avisos)


def _resultado(referencia, novos, omitidas, avisos):
    ids = {e.get("id") for e in novos}
    for e in novos:
        if "overlaps" in e:
            e["overlaps"] = [i for i in e["overlaps"] if i in ids]
    saida = deepcopy(referencia)
    saida["elements"] = novos
    saida["adaptation"] = {"source": deepcopy(referencia), "omitted_elements": omitidas,
                           "requires_visual_review": True, "warning": " ".join(avisos)}
    return saida
