import unittest

from lundercode.cpm.veiculos import ErroAdaptacao, adaptar_plot, identificar_veiculo


class TesteAdaptacaoVeiculos(unittest.TestCase):
    def setUp(self):
        self.plot = {
            "schema": "lundercode.plot/1", "vehicle_side": "left",
            "elements": [{
                "id": "e1", "type": "shape", "content": "faixa", "color": "#112233",
                "position": {"x": .5, "y": .4}, "size": {"w": .3, "h": .2},
                "rotation": 12, "confidence": .8, "region": "lateral_esquerda",
            }],
        }
        self.carroceria = {
            "vista": "lateral_esquerda",
            "regioes": [{
                "nome": "lateral_esquerda", "caixa": [.1, .2, .9, .8],
                "visibilidade": "visivel",
            }],
        }

    def test_identifica_aliases(self):
        self.assertEqual(identificar_veiculo("R35"), "nissan_gtr_r35")
        self.assertEqual(identificar_veiculo("Silvia S12"), "nissan_silvia_s12")

    def test_adapta_posicao_e_tamanho_para_regiao_destino(self):
        resultado = adaptar_plot(self.plot, self.carroceria, "R35", "S12")
        elemento = resultado["elements"][0]
        self.assertEqual(elemento["position"], {"x": .5, "y": .44})
        self.assertEqual(elemento["size"], {"w": .24, "h": .12})
        self.assertEqual(elemento["adapted_region"], "lateral_esquerda")
        self.assertTrue(resultado["adaptation"]["requires_visual_review"])

    def test_nao_inventa_geometria_quando_regiao_nao_existe(self):
        carroceria = {"vista": "frente", "regioes": []}
        with self.assertRaises(ErroAdaptacao):
            adaptar_plot(self.plot, carroceria, "R35", "S12")

    def test_rejeita_veiculo_desconhecido_ou_mesmo(self):
        with self.assertRaises(ErroAdaptacao):
            identificar_veiculo("carro inventado")
        with self.assertRaises(ErroAdaptacao):
            adaptar_plot(self.plot, self.carroceria, "R35", "R35")

    def test_nao_modifica_referencia_original(self):
        original = self.plot["elements"][0]["position"].copy()
        adaptar_plot(self.plot, self.carroceria, "R35", "S12")
        self.assertEqual(self.plot["elements"][0]["position"], original)


if __name__ == "__main__":
    unittest.main()
