import unittest
from busca import tokens


class T(unittest.TestCase):
    def test_basico(self):
        self.assertEqual(tokens('ola mundo'), ['ola', 'mundo'])
