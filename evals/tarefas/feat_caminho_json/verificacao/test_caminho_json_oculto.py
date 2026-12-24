import unittest
from caminho_json import obter as o

D = {"a": {"b": [{"c": 10}, {"c": 20}]}, "n": None, "l": [1, 2, 3], "0": "zero"}


class O(unittest.TestCase):
    def test_aninhado(self):
        self.assertEqual(o(D, "a.b[0].c"), 10)
        self.assertEqual(o(D, "a.b[1].c"), 20)

    def test_indice_negativo(self):
        self.assertEqual(o(D, "l[-1]"), 3)
        self.assertEqual(o(D, "a.b[-2].c"), 10)

    def test_ausentes_devolvem_padrao(self):
        self.assertEqual(o(D, "x.y", "pad"), "pad")
        self.assertEqual(o(D, "l[9]", "pad"), "pad")
        self.assertEqual(o(D, "a.b[0].z", "pad"), "pad")
        self.assertEqual(o(D, "l.nome", "pad"), "pad")

    def test_none_existente_nao_vira_padrao(self):
        self.assertIsNone(o(D, "n", "pad"))

    def test_caminho_vazio_e_chave_numerica_em_dict(self):
        self.assertEqual(o(D, ""), D)
        self.assertEqual(o(D, "0"), "zero")

    def test_passar_por_none(self):
        self.assertEqual(o(D, "n.x", "pad"), "pad")
