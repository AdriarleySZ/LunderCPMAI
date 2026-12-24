import unittest
from gabarito import renderizar


class T(unittest.TestCase):
    def test_basico(self):
        self.assertEqual(renderizar('Olá {nome}', {'nome': 'Ana'}), 'Olá Ana')
