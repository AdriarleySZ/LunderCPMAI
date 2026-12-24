import unittest
from semver import mais_nova


class O(unittest.TestCase):
    def test_numerico(self):
        self.assertTrue(mais_nova("1.10.0", "1.9.9"))
        self.assertFalse(mais_nova("1.9.9", "1.10.0"))

    def test_prefixo_v(self):
        self.assertTrue(mais_nova("v1.2.0", "1.1.0"))
        self.assertFalse(mais_nova("v1.2.0", "V1.2.0"))

    def test_partes_ausentes(self):
        self.assertFalse(mais_nova("1.1", "1.1.0"))
        self.assertFalse(mais_nova("1.1.0", "1.1"))
        self.assertTrue(mais_nova("1.1.1", "1.1"))
        self.assertTrue(mais_nova("2", "1.9.9"))

    def test_iguais(self):
        self.assertFalse(mais_nova("1.0.0", "1.0.0"))
