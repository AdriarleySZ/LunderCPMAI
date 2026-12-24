import json

from lundercode.cpm.visao import nuvem


def test_referencia_preserva_lado_regiao_pintura_e_camadas():
    dado = {
        "vehicle_side": "left", "paint_color": "#123456",
        "elements": [{
            "type": "sticker", "content": "logo", "region": "lateral_esquerda",
            "color": "#FFFFFF", "position": {"x": 0.3, "y": 0.4},
            "size": {"w": 0.2, "h": 0.1}, "rotation": 0, "confidence": 0.9,
        }],
    }
    r = nuvem.referencia(json.dumps(dado))
    assert r["vehicle_side"] == "left"
    assert r["paint_color"] == "#123456"
    assert r["elements"][0]["region"] == "lateral_esquerda"
    assert r["elements"][0]["confidence"] == 0.8
    assert r["descartados"] == 0


def test_referencia_preserva_elemento_sem_regiao_para_compatibilidade():
    dado = {
        "vehicle_side": "left",
        "elements": [{
            "type": "sticker", "content": "logo", "color": "#FFFFFF",
            "position": {"x": 0.3, "y": 0.4}, "size": {"w": 0.2, "h": 0.1},
            "rotation": 0, "confidence": 0.9,
        }],
    }
    r = nuvem.referencia(json.dumps(dado))
    assert len(r["elements"]) == 1
    assert r["elements"][0]["region"] is None
    assert r["descartados"] == 0
    assert r["confianca"] == 0.8


def test_carroceria_reconhece_lateral_e_caixa_visivel():
    dado = {
        "vista": "lateral_direita",
        "regioes": [{
            "nome": "lateral_direita", "parcial": False,
            "caixa": [0.1, 0.2, 0.9, 0.8], "confianca": 0.95,
        }],
    }
    r = nuvem.carroceria(json.dumps(dado))
    assert r["vista"] == "lateral_direita"
    assert r["regioes"][0]["caixa"] == [0.1, 0.2, 0.9, 0.8]
    assert r["confianca"] == 0.8


def test_prompt_aceita_carro_de_perfil_pequeno_na_imagem():
    prompt = nuvem.PEDIDO_CARRO.lower()
    assert "não exija zoom" in prompt
    assert "ocupe uma parte pequena" in prompt
    assert "parcial apenas porque o carro está distante" in prompt


def test_carroceria_aceita_aliases_e_caixa_em_percentual():
    dado = {"view": "left_side", "regions": [{"name": "left_side", "partial": False,
            "bbox": [10, 20, 90, 80], "confidence": 0.91}]}
    r = nuvem.carroceria(json.dumps(dado))
    assert r["vista"] == "lateral_esquerda"
    assert r["regioes"][0]["caixa"] == [0.1, 0.2, 0.9, 0.8]


def test_carroceria_descarta_caixa_invertida_e_minuscula():
    dado = {"vista": "lateral_direita", "regioes": [
        {"nome": "lateral_direita", "caixa": [0.9, 0.2, 0.1, 0.8], "confianca": 0.9},
        {"nome": "lateral_direita", "caixa": [0.2, 0.2, 0.201, 0.21], "confianca": 0.9}]}
    r = nuvem.carroceria(json.dumps(dado))
    assert r["regioes"] == []
