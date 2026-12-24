import unittest
from segredos import redigir


class O(unittest.TestCase):
    def test_vazio_e_none_sao_ignorados(self):
        self.assertEqual(redigir("abc", [""]), "abc")
        self.assertEqual(redigir("abc", [None, "xyzw"]), "abc")

    def test_curtos_sao_ignorados(self):
        self.assertEqual(redigir("o id abc aqui", ["abc"]), "o id abc aqui")

    def test_maior_primeiro(self):
        self.assertEqual(redigir("x abcdefgh y", ["abcd", "abcdefgh"]), "x *** y")

    def test_varios_e_repetidos(self):
        self.assertEqual(redigir("k1k1k1 e tok-9999", ["k1k1k1", "tok-9999", "k1k1k1"]), "*** e ***")

    def test_texto_none(self):
        self.assertEqual(redigir(None, ["abcd"]), "")

    def test_sem_segredos(self):
        self.assertEqual(redigir("oi", None), "oi")
        self.assertEqual(redigir("oi", []), "oi")
