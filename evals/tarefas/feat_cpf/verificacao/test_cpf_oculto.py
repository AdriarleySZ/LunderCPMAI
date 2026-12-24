import unittest
from cpf import validar_cpf as v


class O(unittest.TestCase):
    def test_validos(self):
        for s in ("529.982.247-25", "52998224725", "111.444.777-35", "11144477735"):
            self.assertTrue(v(s), s)

    def test_digito_errado(self):
        self.assertFalse(v("529.982.247-24"))
        self.assertFalse(v("52998224726"))

    def test_repetidos(self):
        for d in "0123456789":
            self.assertFalse(v(d * 11))
        self.assertFalse(v("111.111.111-11"))

    def test_formato(self):
        for s in ("123", "", "529.982.24725", "529-982-247.25", "5299822472a", "529.982.247-255", " 52998224725"):
            self.assertFalse(v(s), repr(s))

    def test_tipos(self):
        for x in (None, 52998224725, ["52998224725"]):
            self.assertFalse(v(x))
