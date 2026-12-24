import unittest
from lru import LRU


class Oculto(unittest.TestCase):
    def test_remove_o_mais_antigo(self):
        c = LRU(2)
        c.put("a", 1)
        c.put("b", 2)
        c.put("c", 3)
        self.assertIsNone(c.get("a"))
        self.assertEqual(len(c), 2)

    def test_get_conta_como_uso(self):
        c = LRU(2)
        c.put("a", 1)
        c.put("b", 2)
        c.get("a")
        c.put("c", 3)
        self.assertEqual(c.get("a"), 1)
        self.assertIsNone(c.get("b"))

    def test_put_existente_atualiza_e_renova(self):
        c = LRU(2)
        c.put("a", 1)
        c.put("b", 2)
        c.put("a", 10)
        c.put("c", 3)
        self.assertEqual(c.get("a"), 10)
        self.assertIsNone(c.get("b"))
        self.assertEqual(len(c), 2)

    def test_padrao(self):
        self.assertEqual(LRU(1).get("x", "nada"), "nada")

    def test_capacidade_invalida(self):
        for cap in (0, -1):
            with self.assertRaises(ValueError):
                LRU(cap)

    def test_valor_none_nao_confunde(self):
        c = LRU(1)
        c.put("a", None)
        self.assertEqual(len(c), 1)

    def test_escala(self):
        c = LRU(1000)
        for i in range(200000):
            c.put(i, i)
        self.assertEqual(len(c), 1000)


if __name__ == "__main__":
    unittest.main()
