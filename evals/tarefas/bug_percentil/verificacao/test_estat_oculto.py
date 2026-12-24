import unittest
from estat import percentil as p


class O(unittest.TestCase):
    def test_interpolacao(self):
        self.assertAlmostEqual(p([1, 2, 3, 4], 50), 2.5)
        self.assertAlmostEqual(p([1, 2, 3, 4], 25), 1.75)
        self.assertAlmostEqual(p([10, 20], 75), 17.5)

    def test_extremos(self):
        self.assertEqual(p([5, 1, 9], 0), 1)
        self.assertEqual(p([5, 1, 9], 100), 9)

    def test_um_elemento(self):
        self.assertEqual(p([7], 33), 7)

    def test_invalidos(self):
        with self.assertRaises(ValueError):
            p([], 50)
        for q in (-1, 101):
            with self.assertRaises(ValueError):
                p([1, 2], q)

    def test_nao_muta(self):
        v = [3, 1, 2]
        p(v, 50)
        self.assertEqual(v, [3, 1, 2])
