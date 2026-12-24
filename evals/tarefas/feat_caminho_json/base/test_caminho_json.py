import unittest
from caminho_json import obter


class T(unittest.TestCase):
    def test_basico(self):
        self.assertEqual(obter({'a': {'b': 1}}, 'a.b'), 1)
