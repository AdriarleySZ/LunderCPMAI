import unittest
from intervalos import intervalo_wilson


class T(unittest.TestCase):
    def test_basico(self):
        lo, hi = intervalo_wilson(5, 10)
        self.assertLess(lo, hi)
