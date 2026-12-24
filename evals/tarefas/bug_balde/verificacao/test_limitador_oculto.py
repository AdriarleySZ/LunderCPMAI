import unittest
from limitador import Balde


class O(unittest.TestCase):
    def test_nao_passa_da_capacidade(self):
        b = Balde(3, 1)
        self.assertTrue(b.tentar(1000))
        self.assertTrue(b.tentar(1000))
        self.assertTrue(b.tentar(1000))
        self.assertFalse(b.tentar(1000))

    def test_recarga(self):
        b = Balde(3, 1)
        for _ in range(3):
            self.assertTrue(b.tentar(0))
        self.assertFalse(b.tentar(0.5))
        self.assertTrue(b.tentar(1.5))
        self.assertFalse(b.tentar(1.5))

    def test_relogio_para_tras(self):
        b = Balde(1, 1)
        self.assertTrue(b.tentar(10))
        self.assertFalse(b.tentar(5))
        self.assertFalse(b.tentar(10.5))
        self.assertTrue(b.tentar(11))

    def test_custo_maior_que_capacidade(self):
        b = Balde(3, 1)
        self.assertFalse(b.tentar(0, custo=5))
        self.assertTrue(b.tentar(0, custo=3))

    def test_custo_invalido(self):
        b = Balde(3, 1)
        for c in (0, -1):
            with self.assertRaises(ValueError):
                b.tentar(0, custo=c)
