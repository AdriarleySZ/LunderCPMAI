"""Criação de plano bilateral a partir de uma referência lateral única."""
from copy import deepcopy


class ErroPlanoBilateral(ValueError):
    pass


def criar_plano_dois_lados(referencia):
    """Duplica camadas laterais para a lateral oposta, sem espelhar texto/letras.

    As coordenadas X são espelhadas dentro da área normalizada da lateral.
    Conteúdo, cor, rotação e ordem permanecem legíveis; o ajuste final depende
    da captura real do segundo lado e da revisão visual.
    """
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
    saida = deepcopy(referencia)
    novas = []
    for item in elementos:
        regiao = item.get("region")
        if regiao not in (None, origem):
            # Camadas de capô/teto/traseira não são duplicadas automaticamente.
            novas.append(item)
            continue
        copia = deepcopy(item)
        copia["id"] = f'{item["id"]}_lado_oposto'
        copia["region"] = destino
        copia["position"] = dict(copia["position"])
        copia["position"]["x"] = round(1.0 - float(copia["position"]["x"]), 6)
        copia["mirrored_position"] = True
        # Não espelha o conteúdo nem a rotação: textos continuam legíveis.
        copia["overlaps"] = []
        novas.append(copia)
    if len(novas) == len(elementos):
        raise ErroPlanoBilateral("Nenhuma camada lateral identificável para duplicar.")
    saida["elements"] = novas
    saida["bilateral"] = {
        "source_side": lado,
        "generated_side": "right" if lado == "left" else "left",
        "method": "mirror_position_keep_text_readable",
        "requires_second_side_capture": True,
        "requires_visual_review": True,
    }
    return saida
