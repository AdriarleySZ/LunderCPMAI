import unittest

from lundercode.cpm.veiculos import ErroAdaptacao, adaptar_plot


def camada(ident, regiao, x=.5):
    return {"id": ident, "region": regiao, "position": {"x": x, "y": .4},
            "size": {"w": .3, "h": .2}, "overlaps": []}


def carro(nome="lateral_esquerda", visibilidade="visivel"):
    return {"regioes": [{"nome": nome, "caixa": [.1, .2, .9, .8], "visibilidade": visibilidade}]}


class TesteAdaptacaoParaImagem(unittest.TestCase):
    def setUp(self):
        self.plot = {"vehicle_side": "left", "elements": [camada("e1", "lateral_esquerda")]}

    def test_encaixa_na_caixa_sem_pedir_veiculo(self):
        e = adaptar_plot(self.plot, carro())["elements"][0]
        self.assertEqual(e["position"], {"x": .5, "y": .44})
        self.assertEqual(e["size"], {"w": .24, "h": .12})
        self.assertEqual(self.plot["elements"][0]["position"], {"x": .5, "y": .4})

    def test_readaptar_nao_acumula(self):
        uma = adaptar_plot(self.plot, carro())
        self.assertEqual(adaptar_plot(uma, carro())["elements"], uma["elements"])

    def test_outro_lado_espelha_posicao(self):
        self.plot["elements"] = [camada("e1", "lateral_esquerda", .25)]
        e = adaptar_plot(self.plot, carro("lateral_direita"))["elements"][0]
        self.assertAlmostEqual(e["position"]["x"], .7)

    def test_plot_dos_dois_lados_usa_so_o_da_foto(self):
        self.plot["elements"].append(camada("e1_lado_oposto", "lateral_direita"))
        r = adaptar_plot(self.plot, carro())
        self.assertEqual([e["id"] for e in r["elements"]], ["e1"])
        self.assertEqual(r["adaptation"]["omitted_elements"], ["e1_lado_oposto"])

    def test_aceita_parte_cortada_com_aviso(self):
        r = adaptar_plot(self.plot, carro(visibilidade="parcial"))
        self.assertIn("cortada", r["adaptation"]["warning"])

    def test_sem_carro_recusa(self):
        with self.assertRaises(ErroAdaptacao):
            adaptar_plot(self.plot, {"regioes": []})


if __name__ == "__main__":
    unittest.main()
