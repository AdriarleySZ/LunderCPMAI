import pytest
from lundercode.cpm.bilateral import ErroPlanoBilateral, criar_plano_dois_lados

def ref(side="left"):
    region="lateral_esquerda" if side=="left" else "lateral_direita"
    return {"schema":"lundercode.plot/1","vehicle_side":side,"paint_color":"#112233",
            "elements":[{"id":"e1","type":"sticker","content":"logo","color":"#FFFFFF",
             "position":{"x":0.2,"y":0.4},"size":{"w":0.2,"h":0.1},
             "rotation":0,"confidence":0.8,"overlaps":[],"region":region}]}

def test_cria_segundo_lado_espelhando_posicao_sem_inverter_texto():
    r=criar_plano_dois_lados(ref()); original,copia=r["elements"]
    assert original["region"]=="lateral_esquerda"
    assert copia["region"]=="lateral_direita"
    assert copia["position"]["x"]==0.8 and copia["content"]=="logo"
    assert r["bilateral"]["requires_second_side_capture"]

def test_origem_direita_gera_esquerda():
    r=criar_plano_dois_lados(ref("right"))
    assert r["elements"][1]["region"]=="lateral_esquerda"

def test_recusa_referencia_sem_lado_identificado():
    with pytest.raises(ErroPlanoBilateral): criar_plano_dois_lados(ref("unknown"))
