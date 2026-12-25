import unittest

from lundercode.cpm.motor import ErroPlotagem, MotorPlotagem, validar_referencia


def referencia(*itens, descartados=0):
    return {"schema": "lundercode.plot/1", "descartados": descartados, "elements": list(itens)}


def camada(ident="e1", **mudancas):
    item = {
        "id": ident, "type": "shape", "content": "faixa", "color": "#123abc",
        "position": {"x": .5, "y": .5}, "size": {"w": .2, "h": .2},
        "rotation": 0, "confidence": .8, "overlaps": [],
    }
    item.update(mudancas)
    return item


class TesteMotorPlotagem(unittest.TestCase):
    def test_normaliza_e_preserva_ordem(self):
        plano = validar_referencia(referencia(camada("fundo"), camada("frente", type="text")))
        self.assertEqual([c["id"] for c in plano], ["fundo", "frente"])
        self.assertEqual([c["ordem"] for c in plano], [0, 1])
        self.assertEqual(plano[0]["cor"], "#123ABC")
        self.assertEqual(plano[0]["estado"], "pendente")

    def test_sobreposicao_filtra_ids_desconhecidos(self):
        plano = validar_referencia(referencia(camada("a", overlaps=["b", "fantasma", "a"]), camada("b")))
        self.assertEqual(plano[0]["sobrepoe"], ["b"])

    def test_rejeita_schema_ou_camadas_invalidas(self):
        with self.assertRaises(ErroPlotagem):
            validar_referencia({"elements": [camada()]})
        with self.assertRaises(ErroPlotagem):
            validar_referencia(referencia(camada(), descartados=1))
        with self.assertRaises(ErroPlotagem):
            validar_referencia(referencia())

    def test_rejeita_confianca_baixa_e_limites(self):
        with self.assertRaises(ErroPlotagem):
            validar_referencia(referencia(camada(confidence=.74)))
        with self.assertRaises(ErroPlotagem):
            validar_referencia(referencia(camada(position={"x": .99, "y": .5})))
        with self.assertRaises(ErroPlotagem):
            validar_referencia(referencia(camada(size={"w": 0, "h": .2})))

    def test_rejeita_ids_duplicados_e_cor_ruim(self):
        with self.assertRaises(ErroPlotagem):
            validar_referencia(referencia(camada("x"), camada("x")))
        with self.assertRaises(ErroPlotagem):
            validar_referencia(referencia(camada(color="red")))

    def test_sessao_bloqueia_gestos_sem_calibracao(self):
        motor = MotorPlotagem(referencia(camada()))
        estado = motor.iniciar()
        self.assertEqual(estado["estado"], "bloqueado")
        self.assertFalse(estado["execucao_habilitada"])
        self.assertEqual(estado["atual"], "e1")
        self.assertEqual(motor.historico[-1]["motivo"], "calibracao_editor_ausente")

    def test_pausa_e_retomada_do_plano(self):
        motor = MotorPlotagem(referencia(camada()))
        self.assertEqual(motor.iniciar()["estado"], "bloqueado")
        self.assertEqual(motor.pausar()["estado"], "pausado")
        self.assertEqual(motor.iniciar()["estado"], "bloqueado")

    def test_cancelamento_e_idempotente(self):
        motor = MotorPlotagem(referencia(camada()))
        self.assertEqual(motor.cancelar()["estado"], "cancelado")
        self.assertEqual(motor.cancelar()["estado"], "cancelado")


if __name__ == "__main__":
    unittest.main()
