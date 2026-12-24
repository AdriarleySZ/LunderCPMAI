import unittest
from estat import percentil


class T(unittest.TestCase):
    def test_mediana_impar(self):
        self.assertEqual(percentil([3, 1, 2], 50), 2)
