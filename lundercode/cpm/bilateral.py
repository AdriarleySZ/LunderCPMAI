"""Criação de plano bilateral a partir de uma referência lateral única."""
from copy import deepcopy


class ErroPlanoBilateral(ValueError):
    pass


def criar_plano_dois_lados(referencia):
    if not isinstance(referencia, dict) or referencia.get("schema") != "lundercode.plot/1":
        raise ErroPlanoBilateral("Referência de plot inválida.")
    elementos = referencia.get("elements")
    if not isinstance(elementos, list) or not elementos:
        raise ErroPlanoBilateral("A referência não contém Vinyls para duplicar.")
    lado = referencia.get("vehicle_side")
    if lado not in ("left", "right"):
        raise ErroPlanoBilateral("A imagem precisa mostrar claramente uma lateral do veículo.")
    origem = "lateral_esquerda" if lado == "left" else "lateral_direita"
    destino = "lateral_direita" if lado == "left" else "lateral_esquerda"
    saida, novas, duplicadas = deepcopy(referencia), [], 0
    for item in elementos:
        regiao = item.get("region")
        if regiao not in (None, origem):
            novas.append(item)
            continue
        original = deepcopy(item)
        original["region"] = origem
        novas.append(original)
        copia = deepcopy(item)
        copia["id"] = f'{item["id"]}_lado_oposto'
        copia["region"] = destino
        copia["position"] = dict(copia["position"])
        copia["position"]["x"] = round(1.0 - float(copia["position"]["x"]), 6)
        copia["overlaps"] = []
        # Mantém letras e logotipos legíveis; espelha apenas a posição.
        novas.append(copia)
        duplicadas += 1
    if not duplicadas:
        raise ErroPlanoBilateral("Nenhuma camada lateral identificável para duplicar.")
    saida["elements"] = novas
    saida["bilateral"] = {"source_side": lado,
        "generated_side": "right" if lado == "left" else "left",
        "method": "mirror_position_keep_text_readable",
        "requires_second_side_capture": True, "requires_visual_review": True}
    return saida
