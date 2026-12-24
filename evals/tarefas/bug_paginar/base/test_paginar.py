import unittest
from paginar import total_paginas


class T(unittest.TestCase):
    def test_exato(self):
        self.assertEqual(total_paginas([1, 2, 3, 4], 2), 2)
