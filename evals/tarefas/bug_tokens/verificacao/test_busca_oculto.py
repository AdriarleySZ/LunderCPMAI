import unittest
from busca import tokens


class O(unittest.TestCase):
    def test_camel(self):
        self.assertEqual(tokens("carregarConfigUsuario"), ["carregar", "config", "usuario"])

    def test_snake_e_acentos(self):
        self.assertEqual(tokens("ação_rápida"), ["acao", "rapida"])

    def test_siglas(self):
        self.assertEqual(tokens("HTTPServer"), ["http", "server"])
        self.assertEqual(tokens("lerXMLArquivo"), ["ler", "xml", "arquivo"])

    def test_numeros(self):
        self.assertEqual(tokens("v2beta"), ["v", "2", "beta"])
        self.assertEqual(tokens("item10"), ["item", "10"])

    def test_vazio_e_simbolos(self):
        self.assertEqual(tokens(""), [])
        self.assertEqual(tokens("!!! --- ???"), [])
