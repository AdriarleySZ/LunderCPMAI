import unittest
from csv_simples import dividir_csv


class T(unittest.TestCase):
    def test_basico(self):
        self.assertEqual(dividir_csv('a,b'), ['a', 'b'])
