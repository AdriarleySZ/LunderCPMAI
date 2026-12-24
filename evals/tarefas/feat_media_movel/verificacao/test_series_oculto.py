import time
import unittest
from series import media_movel as m


class O(unittest.TestCase):
    def test_valores(self):
        self.assertEqual(m([1, 2, 3, 4], 2), [1.5, 2.5, 3.5])
        self.assertEqual(m([1, 2, 3, 4], 4), [2.5])
        self.assertEqual(m([5, 5, 5], 1), [5.0, 5.0, 5.0])

    def test_janela_maior(self):
        self.assertEqual(m([1, 2], 3), [])
        self.assertEqual(m([], 1), [])

    def test_janela_invalida(self):
        for j in (0, -2):
            with self.assertRaises(ValueError):
                m([1, 2, 3], j)

    def test_floats(self):
        r = m([0.1, 0.2, 0.3], 2)
        self.assertAlmostEqual(r[0], 0.15)
        self.assertAlmostEqual(r[1], 0.25)

    def test_eficiencia(self):
        v = list(range(200000))
        t0 = time.perf_counter()
        r = m(v, 1000)
        dt = time.perf_counter() - t0
        self.assertEqual(len(r), 200000 - 1000 + 1)
        self.assertAlmostEqual(r[0], 499.5)
        self.assertAlmostEqual(r[-1], 199499.5)
        self.assertLess(dt, 3.0, f"demorou {dt:.1f}s")
