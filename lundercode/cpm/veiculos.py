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


def adaptar_plot(referencia, carroceria):
    """Reposiciona as camadas nas partes visíveis do carro da imagem."""
    # readaptar sempre parte do plot original, nunca de coordenadas já convertidas
    if isinstance(referencia, dict) and "adaptation" in referencia:
        referencia = referencia["adaptation"]["source"]
    elementos = referencia.get("elements") if isinstance(referencia, dict) else None
    if not isinstance(elementos, list) or not elementos:
        raise ErroAdaptacao("A referência não contém camadas.")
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
    ids = {e.get("id") for e in novos}
    for e in novos:
        if "overlaps" in e:
            e["overlaps"] = [i for i in e["overlaps"] if i in ids]
    saida["elements"] = novos
    avisos = ["Confira escala e perspectiva na prévia."]
    if omitidas:
        avisos.append(f"{len(omitidas)} camada(s) ficaram de fora porque a parte do carro não aparece na foto.")
    if parciais:
        avisos.append("Parte do carro aparece cortada; o encaixe pode ficar impreciso.")
    saida["adaptation"] = {"source": deepcopy(referencia), "omitted_elements": omitidas,
                           "requires_visual_review": True, "warning": " ".join(avisos)}
    return saida
