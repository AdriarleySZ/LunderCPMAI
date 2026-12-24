import unittest
from csv_simples import dividir_csv as d


class O(unittest.TestCase):
    def test_simples_e_espacos(self):
        self.assertEqual(d("a,b,c"), ["a", "b", "c"])
        self.assertEqual(d(" a , b "), ["a", "b"])

    def test_virgula_entre_aspas(self):
        self.assertEqual(d('"a,b",c'), ["a,b", "c"])

    def test_aspas_escapadas(self):
        self.assertEqual(d('"diz ""oi""",x'), ['diz "oi"', "x"])

    def test_espacos_dentro_das_aspas_ficam(self):
        self.assertEqual(d('" x ",y'), [" x ", "y"])

    def test_vazios(self):
        self.assertEqual(d(""), [""])
        self.assertEqual(d("a,"), ["a", ""])
        self.assertEqual(d(",,"), ["", "", ""])
