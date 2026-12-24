import pytest
from lundercode.cpm.camera import ErroCamera, mover_camera_lateral

class Driver:
    def __init__(self, front=True, ok=True):
        self.front, self.ok, self.calls = front, ok, []
    def status(self):
        return {"cpm_na_frente": self.front}
    def gesto(self, *args):
        self.calls.append(args)
        return self.ok

FAIXA = [0.08, 0.18, 0.92, 0.70]

def test_movimento_camera_fica_na_area_central():
    d = Driver()
    r = mover_camera_lateral(d, FAIXA, "esquerda")
    assert r["ok"] and r["requer_confirmacao_visual"]
    x1, y1, x2, y2, _ = d.calls[0]
    assert x1 == x2
    assert 0.18 <= y1 <= 0.70 and 0.18 <= y2 <= 0.70

@pytest.mark.parametrize("faixa", [
    [0.1, 0.72, 0.9, 0.95], [0.1, 0.1, 0.9, 0.4],
    [0.1, 0.2, 0.2, 0.7], [0.9, 0.2, 0.1, 0.7],
])
def test_recusa_area_fora_da_camera(faixa):
    with pytest.raises(ErroCamera):
        mover_camera_lateral(Driver(), faixa)

def test_recusa_cpm_fora_de_primeiro_plano():
    with pytest.raises(ErroCamera):
        mover_camera_lateral(Driver(front=False), FAIXA)

def test_interrompe_se_android_nao_confirmar():
    with pytest.raises(ErroCamera, match="não confirmou"):
        mover_camera_lateral(Driver(ok=False), FAIXA)
