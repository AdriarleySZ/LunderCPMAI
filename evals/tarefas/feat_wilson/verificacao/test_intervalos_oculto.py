import unittest
from intervalos import intervalo_wilson as w


class O(unittest.TestCase):
    def par(self, got, esp):
        self.assertAlmostEqual(got[0], esp[0], places=3)
        self.assertAlmostEqual(got[1], esp[1], places=3)

    def test_meio(self):
        self.par(w(5, 10), (0.2366, 0.7634))

    def test_extremos(self):
        self.par(w(0, 10), (0.0, 0.2775))
        self.par(w(10, 10), (0.7225, 1.0))

    def test_z_diferente(self):
        self.par(w(5, 10, z=1.0), (0.3492, 0.6508))

    def test_n_zero(self):
        self.assertEqual(w(0, 0), (0.0, 0.0))

    def test_invalidos(self):
        for args in ((-1, 5), (1, -5), (6, 5)):
            with self.assertRaises(ValueError):
                w(*args)

    def test_limites_0_1(self):
        lo, hi = w(1, 1)
        self.assertGreaterEqual(lo, 0.0)
        self.assertLessEqual(hi, 1.0)
