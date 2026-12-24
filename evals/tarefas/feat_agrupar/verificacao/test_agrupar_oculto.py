import unittest
from agrupar import agrupar_por as g


class O(unittest.TestCase):
    def test_funcao_e_ordem_das_chaves(self):
        r = g(["bb", "a", "cc", "d", "eee"], len)
        self.assertEqual(r, {2: ["bb", "cc"], 1: ["a", "d"], 3: ["eee"]})
        self.assertEqual(list(r), [2, 1, 3])

    def test_chave_texto(self):
        itens = [{"t": "x", "v": 1}, {"t": "y", "v": 2}, {"t": "x", "v": 3}]
        r = g(itens, "t")
        self.assertEqual(r["x"], [{"t": "x", "v": 1}, {"t": "x", "v": 3}])
        self.assertEqual(list(r), ["x", "y"])

    def test_sem_a_chave_vai_para_none(self):
        self.assertEqual(g([{"t": 1}, {"z": 2}], "t"), {1: [{"t": 1}], None: [{"z": 2}]})

    def test_vazio_e_iteravel(self):
        self.assertEqual(g([], len), {})
        self.assertEqual(g(iter("aab"), lambda c: c), {"a": ["a", "a"], "b": ["b"]})
