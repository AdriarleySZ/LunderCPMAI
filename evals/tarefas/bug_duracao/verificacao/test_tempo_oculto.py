import unittest
from tempo import formatar_duracao as f


class O(unittest.TestCase):
    def test_formatos(self):
        self.assertEqual(f(3725), "1h 02m 05s")
        self.assertEqual(f(125), "2m 05s")
        self.assertEqual(f(5), "5s")
        self.assertEqual(f(0), "0s")

    def test_limites(self):
        self.assertEqual(f(60), "1m 00s")
        self.assertEqual(f(3600), "1h 00m 00s")
        self.assertEqual(f(59), "59s")
        self.assertEqual(f(90000), "25h 00m 00s")

    def test_float(self):
        self.assertEqual(f(65.9), "1m 05s")

    def test_negativo(self):
        with self.assertRaises(ValueError):
            f(-1)
