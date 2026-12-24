import unittest
from paginar import paginar, total_paginas


class O(unittest.TestCase):
    def test_paginas_a_partir_de_1(self):
        v = list(range(1, 8))
        self.assertEqual(paginar(v, 1, 3), [1, 2, 3])
        self.assertEqual(paginar(v, 2, 3), [4, 5, 6])
        self.assertEqual(paginar(v, 3, 3), [7])

    def test_alem_da_ultima(self):
        self.assertEqual(paginar([1, 2], 5, 3), [])

    def test_invalidos(self):
        for args in ((0, 3), (-1, 3), (1, 0), (1, -2)):
            with self.assertRaises(ValueError):
                paginar([1], *args)
        with self.assertRaises(ValueError):
            total_paginas([1], 0)

    def test_total(self):
        self.assertEqual(total_paginas(list(range(7)), 3), 3)
        self.assertEqual(total_paginas(list(range(6)), 3), 2)
        self.assertEqual(total_paginas([], 3), 0)

    def test_nao_muta(self):
        v = [1, 2, 3]
        paginar(v, 1, 2)
        self.assertEqual(v, [1, 2, 3])
