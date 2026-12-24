import unittest
from precos import total_com_desconto as t


class T(unittest.TestCase):
    def test_sem_cupom(self):
        self.assertEqual(t([(10, 2), (5, 1)]), 25.0)

    def test_quantidade(self):
        self.assertEqual(t([(10, 3)]), 30)

    def test_dez_no_limite(self):
        self.assertEqual(t([(50, 1)], "DEZ"), 45.0)

    def test_dez_valor(self):
        self.assertEqual(t([(100, 1)], "DEZ"), 90.0)

    def test_dez_abaixo_do_minimo(self):
        self.assertEqual(t([(49.99, 1)], "DEZ"), 49.99)

    def test_vinte_no_limite(self):
        self.assertEqual(t([(100, 1)], "VINTE"), 80.0)

    def test_vinte_abaixo_do_minimo(self):
        self.assertEqual(t([(99, 1)], "VINTE"), 99.0)

    def test_cupom_desconhecido(self):
        self.assertEqual(t([(100, 1)], "XYZ"), 100.0)

    def test_arredonda_em_duas_casas(self):
        self.assertEqual(t([(10.55, 1)]), 10.55)
        self.assertEqual(t([(33.33, 3)], "DEZ"), 89.99)

    def test_vazio(self):
        self.assertEqual(t([]), 0)
