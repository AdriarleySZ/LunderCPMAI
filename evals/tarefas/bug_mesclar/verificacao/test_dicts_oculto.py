import unittest
from dicts import mesclar


class O(unittest.TestCase):
    def test_profundo(self):
        r = mesclar({"a": {"x": 1, "y": 2}, "k": 1}, {"a": {"y": 3, "z": 4}})
        self.assertEqual(r, {"a": {"x": 1, "y": 3, "z": 4}, "k": 1})

    def test_listas_sao_substituidas(self):
        self.assertEqual(mesclar({"l": [1, 2]}, {"l": [3]}), {"l": [3]})

    def test_tipo_muda(self):
        self.assertEqual(mesclar({"a": {"x": 1}}, {"a": 5}), {"a": 5})
        self.assertEqual(mesclar({"a": 5}, {"a": {"x": 1}}), {"a": {"x": 1}})

    def test_nao_muta_entradas(self):
        a, b = {"a": {"x": 1}}, {"a": {"y": 2}}
        mesclar(a, b)
        self.assertEqual(a, {"a": {"x": 1}})
        self.assertEqual(b, {"a": {"y": 2}})

    def test_resultado_independente(self):
        a, b = {"a": {"x": [1]}}, {"b": {"y": [2]}}
        r = mesclar(a, b)
        r["a"]["x"].append(9)
        r["b"]["y"].append(9)
        self.assertEqual(a, {"a": {"x": [1]}})
        self.assertEqual(b, {"b": {"y": [2]}})
