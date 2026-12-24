import unittest
from fila import Fila


class T(unittest.TestCase):
    def test_basico(self):
        f = Fila()
        f.push('a', 1)
        self.assertEqual(f.pop(), 'a')
