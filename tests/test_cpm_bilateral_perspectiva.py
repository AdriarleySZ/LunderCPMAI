import pytest

from lundercode.cpm.bilateral import (
    ErroPlanoBilateral, criar_plano_dois_lados, ajustar_lado_oposto,
)


def referencia():
    return {
        "schema": "lundercode.plot/1", "vehicle_side": "left",
        "elements": [{
            "id": "e1", "type": "sticker", "content": "logo", "color": "#FFFFFF",
            "position": {"x": 0.2, "y": 0.4}, "size": {"w": 0.2, "h": 0.1},
            "rotation": 0, "confidence": 0.8, "overlaps": [],
            "region": "lateral_esquerda",
        }],
    }


def carroceria(vista="lateral_direita", confianca=0.8):
    return {
        "vista": vista, "confianca": confianca,
        "regioes": [{
            "nome": vista, "caixa": [0.1, 0.2, 0.9, 0.8],
            "visibilidade": "visivel", "confianca": confianca,
        }],
    }


def test_ajusta_clone_com_caixa_da_nova_perspectiva():
    plano = criar_plano_dois_lados(referencia())
    ajustado = ajustar_lado_oposto(plano, carroceria())
    original, clone = ajustado["elements"]
    assert original["position"] == {"x": 0.2, "y": 0.4}
    assert clone["position"] == {"x": 0.74, "y": 0.44}
    assert clone["size"] == {"w": 0.16, "h": 0.06}
    assert clone["position_confidence"] == 0.8
    assert clone["position_method"] == "region_box_projection"
    assert ajustado["bilateral"]["second_side_capture"]["adjusted_layers"] == 1


def test_recusa_lateral_errada():
    plano = criar_plano_dois_lados(referencia())
    with pytest.raises(ErroPlanoBilateral, match="lateral oposta"):
        ajustar_lado_oposto(plano, carroceria("lateral_esquerda"))


def test_recusa_confianca_baixa():
    plano = criar_plano_dois_lados(referencia())
    with pytest.raises(ErroPlanoBilateral, match="confiança"):
        ajustar_lado_oposto(plano, carroceria(confianca=0.5))
