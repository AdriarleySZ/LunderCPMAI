import unittest
from fila import Fila


class O(unittest.TestCase):
    def test_menor_prioridade_primeiro(self):
        f = Fila()
        f.push("c", 3)
        f.push("a", 1)
        f.push("b", 2)
        self.assertEqual([f.pop(), f.pop(), f.pop()], ["a", "b", "c"])

    def test_empate_fifo(self):
        f = Fila()
        for i in range(5):
            f.push(i, 7)
        self.assertEqual([f.pop() for _ in range(5)], [0, 1, 2, 3, 4])

    def test_itens_nao_comparaveis(self):
        f = Fila()
        f.push({"x": 1}, 1)
        f.push({"y": 2}, 1)
        self.assertEqual(f.pop(), {"x": 1})

    def test_peek_e_len(self):
        f = Fila()
        f.push("a")
        f.push("b", -1)
        self.assertEqual(len(f), 2)
        self.assertEqual(f.peek(), "b")
        self.assertEqual(len(f), 2)

    def test_vazia(self):
        f = Fila()
        for op in (f.pop, f.peek):
            with self.assertRaises(IndexError):
                op()
        self.assertEqual(len(f), 0)
