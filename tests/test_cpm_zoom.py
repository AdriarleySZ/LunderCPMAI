import pytest

from lundercode.cpm.zoom import ErroZoom, gesto_zoom, ajustar_enquadramento

FAIXA = [0.1, 0.15, 0.9, 0.7]


class Driver:
    def __init__(self, front=True, ok=True):
        self.front, self.ok, self.pins, self.frame = front, ok, [], 0

    def assinatura_quadro(self, faixa): return [self.frame] * (48 * 27)

    def status(self):
        return {"cpm_na_frente": self.front}

    def pinch(self, *args):
        self.pins.append(args)
        self.frame += 8
        return self.ok


def visao(caixa, confianca=0.8, vista="lateral_direita"):
    return {
        "vista": vista, "confianca": confianca,
        "regioes": [{
            "nome": vista, "caixa": caixa,
            "visibilidade": "visivel", "confianca": confianca,
        }],
    }


def test_zoom_aproximar_abre_dois_dedos():
    d = Driver()
    r = gesto_zoom(d, FAIXA, [0.4, 0.25, 0.6, 0.55], "aproximar")
    assert r["ok"] and len(d.pins) == 1
    ax1, _, bx1, _, ax2, _, bx2, _, _ = d.pins[0]
    assert bx1 - ax1 < bx2 - ax2


def test_zoom_afastar_fecha_dois_dedos():
    d = Driver()
    gesto_zoom(d, FAIXA, [0.2, 0.2, 0.8, 0.65], "afastar")
    ax1, _, bx1, _, ax2, _, bx2, _, _ = d.pins[0]
    assert bx1 - ax1 > bx2 - ax2


def test_zoom_recusa_caixa_fora_da_area():
    with pytest.raises(ErroZoom, match="fora"):
        gesto_zoom(Driver(), FAIXA, [0.01, 0.2, 0.2, 0.5])


def test_zoom_recusa_cpm_em_background():
    with pytest.raises(ErroZoom, match="primeiro plano"):
        gesto_zoom(Driver(front=False), FAIXA, [0.3, 0.2, 0.7, 0.6])


def test_zoom_recusa_android_sem_multitouch():
    class SemPinch:
        def status(self): return {"cpm_na_frente": True}
    with pytest.raises(ErroZoom, match="multitouch"):
        gesto_zoom(SemPinch(), FAIXA, [0.3, 0.2, 0.7, 0.6])


def test_autozoom_reenquadra_e_reanalisa_apos_gesto():
    d = Driver()
    imagens = iter(["captura1", "captura2"])
    visoes = iter([
        visao([0.2, 0.2, 0.8, 0.65]),  # grande demais: afasta
        visao([0.3, 0.25, 0.7, 0.55]),  # enquadramento bom
    ])
    r = ajustar_enquadramento(d, FAIXA, lambda: next(imagens), lambda _: next(visoes),
                              "lateral_direita", dormir=lambda _: None)
    assert r["ok"] and r["ajustes"] == 1
    assert r["imagem"] == "captura2"
    assert d.pins


def test_autozoom_nao_mexe_se_lateral_nao_bater():
    with pytest.raises(ErroZoom, match="lateral esperada"):
        ajustar_enquadramento(Driver(), FAIXA, lambda: object(),
                              lambda _: visao([0.3, 0.2, 0.7, 0.6], vista="lateral_esquerda"),
                              "lateral_direita", dormir=lambda _: None)


def test_autozoom_interrompe_com_confianca_baixa():
    with pytest.raises(ErroZoom, match="Confiança baixa"):
        ajustar_enquadramento(Driver(), FAIXA, lambda: object(),
                              lambda _: visao([0.3, 0.2, 0.7, 0.6], confianca=0.5),
                              "lateral_direita", dormir=lambda _: None)


def test_zoom_recorta_caixa_com_maioria_dentro_da_area():
    d = Driver()
    resultado = gesto_zoom(d, FAIXA, [0.05, 0.2, 0.7, 0.6])
    assert resultado["ok"] is True
    assert len(d.pins) == 1


def test_zoom_recusa_caixa_com_menos_de_60_por_cento_dentro():
    with pytest.raises(ErroZoom, match="fora"):
        gesto_zoom(Driver(), FAIXA, [-0.5, 0.2, 0.4, 0.6])
