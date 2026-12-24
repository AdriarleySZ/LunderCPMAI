import unittest
from texto import slugify


class Oculto(unittest.TestCase):
    def test_acentos(self):
        self.assertEqual(slugify("Coração à Ação"), "coracao-a-acao")

    def test_simbolos_viram_um_hifen(self):
        self.assertEqual(slugify("a --- b!!!c"), "a-b-c")

    def test_bordas(self):
        self.assertEqual(slugify("  --Oi!--  "), "oi")

    def test_vazio_e_simbolos(self):
        self.assertEqual(slugify(""), "")
        self.assertEqual(slugify("!!!"), "")

    def test_corte_sem_hifen_final(self):
        self.assertEqual(slugify("abc def ghi", max_len=4), "abc")
        self.assertEqual(slugify("abcdef", max_len=3), "abc")

    def test_digitos(self):
        self.assertEqual(slugify("Versão 2.0"), "versao-2-0")


if __name__ == "__main__":
    unittest.main()
