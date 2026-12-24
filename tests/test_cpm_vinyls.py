import pytest

from lundercode.cpm.vinyls import ErroVinyls, deslizar_catalogo


class Driver:
    def __init__(self, frente=True, resultado=True):
        self.frente, self.resultado, self.gestos, self.frame = frente, resultado, [], 0

    def assinatura_quadro(self, faixa): return [self.frame] * (48 * 27)

    def status(self):
        return {"cpm_na_frente": self.frente}

    def gesto(self, *args):
        self.gestos.append(args)
        self.frame += 8
        return self.resultado


def test_desliza_para_esquerda_dentro_do_catalogo_inferior():
    d = Driver()
    r = deslizar_catalogo(d, [0.08, 0.72, 0.92, 0.91], "esquerda")
    assert r["ok"] is True and r["validacao_visual"]["mudou"]
    x1, y1, x2, y2, ms = d.gestos[0]
    assert x1 > x2
    assert y1 == y2
    assert 0.72 <= y1 <= 0.91
    assert ms == 420


def test_direita_retorna_no_catalogo():
    d = Driver()
    deslizar_catalogo(d, [0.08, 0.72, 0.92, 0.91], "direita")
    assert d.gestos[0][0] < d.gestos[0][2]


@pytest.mark.parametrize("faixa", [
    [0.1, 0.2, 0.9, 0.4], [0.1, 0.72, 0.2, 0.9],
    [0.1, 0.72, 0.9, 0.99], [0.9, 0.72, 0.1, 0.9],
])
def test_recusa_faixa_que_nao_e_catalogo_inferior(faixa):
    with pytest.raises(ErroVinyls):
        deslizar_catalogo(Driver(), faixa)


def test_recusa_cpm_fora_de_primeiro_plano():
    with pytest.raises(ErroVinyls, match="primeiro plano"):
        deslizar_catalogo(Driver(frente=False), [0.08, 0.72, 0.92, 0.91])


def test_falha_do_gesto_interrompe_fluxo():
    with pytest.raises(ErroVinyls, match="não confirmou"):
        deslizar_catalogo(Driver(resultado=False), [0.08, 0.72, 0.92, 0.91])


def test_duracao_fora_do_limite_e_recusada():
    with pytest.raises(ErroVinyls):
        deslizar_catalogo(Driver(), [0.08, 0.72, 0.92, 0.91], duracao_ms=5000)
