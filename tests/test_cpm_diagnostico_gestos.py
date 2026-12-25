from lundercode.cpm.diagnostico_gestos import capturar_assinatura, validar_mudanca_visual


class Driver:
    def __init__(self, frame=0):
        self.frame = frame

    def assinatura_quadro(self, faixa):
        return [self.frame] * (48 * 27)


def test_detecta_alteracao_visual_real():
    driver = Driver(0)
    antes = capturar_assinatura(driver, [0.1, 0.1, 0.9, 0.7])
    driver.frame = 12
    resultado = validar_mudanca_visual(driver, [0.1, 0.1, 0.9, 0.7], antes, esperar=0)
    assert resultado["verificado"] is True
    assert resultado["mudou"] is True


def test_nao_confunde_gesto_enviado_com_mudanca_visual():
    driver = Driver(0)
    antes = capturar_assinatura(driver, [0.1, 0.1, 0.9, 0.7])
    resultado = validar_mudanca_visual(driver, [0.1, 0.1, 0.9, 0.7], antes, esperar=0)
    assert resultado["verificado"] is True
    assert resultado["mudou"] is False
    assert "imagem" in resultado["motivo"]


def test_sem_captura_anterior_nao_libera_validacao():
    resultado = validar_mudanca_visual(Driver(), [0.1, 0.1, 0.9, 0.7], None, esperar=0)
    assert resultado["verificado"] is False
    assert resultado["mudou"] is False
