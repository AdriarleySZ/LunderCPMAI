import unittest
from maquina import Maquina


class T(unittest.TestCase):
    def test_basico(self):
        m = Maquina({'a': ['b'], 'b': []}, 'a')
        m.ir('b')
        self.assertEqual(m.estado, 'b')
