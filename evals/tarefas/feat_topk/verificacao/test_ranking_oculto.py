import unittest
from ranking import top_k


class O(unittest.TestCase):
    def test_sentidos(self):
        self.assertEqual(top_k([3, 1, 2], 2, desc=False), [1, 2])
        self.assertEqual(top_k([3, 1, 2], 2), [3, 2])

    def test_chave(self):
        itens = [{"n": 1}, {"n": 5}, {"n": 3}]
        self.assertEqual(top_k(itens, 2, chave=lambda x: x["n"]), [{"n": 5}, {"n": 3}])

    def test_empates_mantem_ordem_original(self):
        v = [("a", 1), ("b", 1), ("c", 2), ("d", 1)]
        self.assertEqual(top_k(v, 3, chave=lambda x: x[1]), [("c", 2), ("a", 1), ("b", 1)])
        self.assertEqual(top_k(v, 3, chave=lambda x: x[1], desc=False), [("a", 1), ("b", 1), ("d", 1)])

    def test_limites_de_k(self):
        self.assertEqual(top_k([1, 2], 10), [2, 1])
        self.assertEqual(top_k([1, 2], 0), [])
        self.assertEqual(top_k([1, 2], -3), [])

    def test_iteravel_e_sem_mutar(self):
        v = [3, 1, 2]
        r = top_k(v, 3)
        self.assertEqual(v, [3, 1, 2])
        self.assertIsNot(r, v)
        self.assertEqual(top_k(iter([2, 9, 4]), 2), [9, 4])
        self.assertEqual(top_k(["bb", "a", "ccc"], 1, chave=len), ["ccc"])
