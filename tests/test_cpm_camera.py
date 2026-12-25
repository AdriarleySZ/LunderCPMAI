import pytest
from lundercode.cpm.camera import ErroCamera, mover_camera_lateral

FAIXA=[0.08,0.18,0.92,0.70]
class Driver:
    def __init__(self,front=True,ok=True): self.front,self.ok,self.calls,self.frame=front,ok,[],0
    def assinatura_quadro(self,faixa): return [self.frame] * (48*27)
    def status(self): return {"cpm_na_frente":self.front}
    def gesto(self,*args): self.calls.append(args); self.frame += 8; return self.ok

def test_camera_gira_com_gesto_horizontal_na_area_central():
    d=Driver(); r=mover_camera_lateral(d,FAIXA,"esquerda")
    assert r["ok"] and r["validacao_visual"]["mudou"]
    x1,y1,x2,y2,_=d.calls[0]
    assert y1==y2 and x1>x2
    assert 0.08<=x1<=0.92 and 0.08<=x2<=0.92

@pytest.mark.parametrize("faixa",[
 [0.1,0.72,0.9,0.95],[0.1,0.01,0.9,0.4],
 [0.1,0.2,0.2,0.7],[0.9,0.2,0.1,0.7]])
def test_recusa_area_fora_da_camera(faixa):
    with pytest.raises(ErroCamera): mover_camera_lateral(Driver(),faixa)

def test_recusa_cpm_fora_de_primeiro_plano():
    with pytest.raises(ErroCamera): mover_camera_lateral(Driver(front=False),FAIXA)

def test_interrompe_se_android_nao_confirmar():
    with pytest.raises(ErroCamera,match="não confirmou"):
        mover_camera_lateral(Driver(ok=False),FAIXA)

def test_desvia_de_janela_sobre_o_meio_do_carro():
    class ComJanela(Driver):
        def gesto(self, x1, y1, x2, y2, ms):
            self.ultimo = y1
            return y1 > 0.45 and super().gesto(x1, y1, x2, y2, ms) is not False

    d = ComJanela()
    try:
        mover_camera_lateral(d, [0.1, 0.2, 0.9, 0.6])
    except ErroCamera as e:
        assert "janela" not in str(e)
    assert d.ultimo > 0.45
