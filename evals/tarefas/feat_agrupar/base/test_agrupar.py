import unittest
from agrupar import agrupar_por


class T(unittest.TestCase):
    def test_basico(self):
        self.assertEqual(agrupar_por([1, 2, 3], lambda x: x % 2), {1: [1, 3], 0: [2]})
