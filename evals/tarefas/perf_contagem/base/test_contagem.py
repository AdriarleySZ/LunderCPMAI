import unittest
from contagem import contar_unicas


class T(unittest.TestCase):
    def test_basico(self):
        self.assertEqual(contar_unicas(['a', 'b', 'a']), 2)
