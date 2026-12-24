import unittest
from listas import dedupe


class O(unittest.TestCase):
    def test_ordem(self):
        self.assertEqual(dedupe([3, 1, 3, 2, 1]), [3, 1, 2])

    def test_nao_hasheaveis(self):
        self.assertEqual(dedupe([{"a": 1}, {"a": 1}, {"b": 2}, [1], [1]]), [{"a": 1}, {"b": 2}, [1]])

    def test_misturado(self):
        self.assertEqual(dedupe(["x", {"k": 1}, "x", {"k": 1}, 5]), ["x", {"k": 1}, 5])

    def test_nao_muta_e_aceita_iteravel(self):
        v = [1, 1, 2]
        r = dedupe(v)
        self.assertEqual(v, [1, 1, 2])
        self.assertIsNot(r, v)
        self.assertEqual(dedupe(iter("aab")), ["a", "b"])
        self.assertEqual(dedupe([]), [])
