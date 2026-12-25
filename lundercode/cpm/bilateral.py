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
        copia["rotation"] = (360 - float(copia.get("rotation", 0))) % 360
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


def ajustar_lado_oposto(referencia, carroceria):
    """Ajusta apenas as camadas clonadas usando a caixa observada na nova perspectiva."""
    from .motor import CONFIANCA_MINIMA

    bilateral = referencia.get("bilateral") if isinstance(referencia, dict) else None
    if not isinstance(bilateral, dict):
        raise ErroPlanoBilateral("O plano ainda não foi preparado para dois lados.")
    lado = bilateral.get("generated_side")
    vista_esperada = "lateral_esquerda" if lado == "left" else "lateral_direita" if lado == "right" else None
    if not vista_esperada or not isinstance(carroceria, dict) or carroceria.get("vista") != vista_esperada:
        raise ErroPlanoBilateral("A câmera ainda não mostra claramente a lateral oposta esperada.")
    if carroceria.get("confianca", 0) < CONFIANCA_MINIMA:
        raise ErroPlanoBilateral("A confiança da nova captura é baixa; gire ou enquadre o carro novamente.")
    caixas = {}
    for regiao in carroceria.get("regioes", []):
        if regiao.get("nome") == vista_esperada and regiao.get("visibilidade") == "visivel":
            caixa = regiao.get("caixa")
            if isinstance(caixa, (list, tuple)) and len(caixa) == 4:
                x1, y1, x2, y2 = map(float, caixa)
                if 0 <= x1 < x2 <= 1 and 0 <= y1 < y2 <= 1:
                    caixas[vista_esperada] = (x1, y1, x2, y2)
    if vista_esperada not in caixas:
        raise ErroPlanoBilateral("A lateral oposta não foi delimitada na captura.")
    x1, y1, x2, y2 = caixas[vista_esperada]
    largura, altura = x2 - x1, y2 - y1
    from copy import deepcopy
    saida = deepcopy(referencia)
    ajustadas = 0
    for item in saida.get("elements", []):
        if not str(item.get("id", "")).endswith("_lado_oposto"):
            continue
        if item.get("region") != vista_esperada:
            continue
        pos, tam = item["position"], item["size"]
        item["position"] = {"x": round(x1 + float(pos["x"]) * largura, 6),
                            "y": round(y1 + float(pos["y"]) * altura, 6)}
        item["size"] = {"w": round(float(tam["w"]) * largura, 6),
                        "h": round(float(tam["h"]) * altura, 6)}
        px, py = item["position"]["x"], item["position"]["y"]
        sw, sh = item["size"]["w"], item["size"]["h"]
        if px - sw / 2 < x1 or px + sw / 2 > x2 or py - sh / 2 < y1 or py + sh / 2 > y2:
            raise ErroPlanoBilateral(
                f"A camada {item.get('id')} ultrapassa a carroceria detectada. "
                "Ajuste a posição ou reduza o adesivo antes de continuar."
            )
        item["position_confidence"] = round(min(float(item.get("confidence", 0)), float(carroceria["confianca"])), 2)
        item["position_method"] = "region_box_projection"
        ajustadas += 1
    if not ajustadas:
        raise ErroPlanoBilateral("Nenhuma camada clonada corresponde à lateral oposta.")
    saida["bilateral"]["second_side_capture"] = {
        "vista": carroceria["vista"], "confianca": carroceria["confianca"],
        "region_box": list(caixas[vista_esperada]), "adjusted_layers": ajustadas,
        "visual_review_required": True,
    }
    return saida
