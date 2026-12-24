import time
import unittest
from contagem import contar_unicas as c


class O(unittest.TestCase):
    def test_normalizacao(self):
        self.assertEqual(c(["Ana", "ana", " ANA ", "bia"]), 2)

    def test_vazias(self):
        self.assertEqual(c(["", "  ", "a"]), 1)
        self.assertEqual(c([]), 0)

    def test_aceita_iteravel(self):
        self.assertEqual(c(iter(["x", "X", "y"])), 2)

    def test_velocidade(self):
        palavras = [f"w{i}" for i in range(15000)] * 2
        t0 = time.perf_counter()
        n = c(palavras)
        dt = time.perf_counter() - t0
        self.assertEqual(n, 15000)
        self.assertLess(dt, 1.5, f"demorou {dt:.1f}s")
