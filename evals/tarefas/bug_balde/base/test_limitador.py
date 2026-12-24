import unittest
from limitador import Balde


class T(unittest.TestCase):
    def test_basico(self):
        b = Balde(2, 1)
        self.assertTrue(b.tentar(0))
        self.assertTrue(b.tentar(0))
        self.assertFalse(b.tentar(0))
