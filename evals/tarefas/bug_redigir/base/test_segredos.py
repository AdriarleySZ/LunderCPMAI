import unittest
from segredos import redigir


class T(unittest.TestCase):
    def test_basico(self):
        self.assertEqual(redigir('chave abcd1234 ok', ['abcd1234']), 'chave *** ok')
