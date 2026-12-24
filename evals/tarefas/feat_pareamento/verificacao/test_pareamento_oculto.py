import unittest
from pareamento import Bloqueado, Expirado, Pareamento, PareamentoErro


class Relogio:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class O(unittest.TestCase):
    def test_certo_e_errado(self):
        p = Pareamento("123456")
        self.assertFalse(p.verificar("000000"))
        self.assertTrue(p.verificar("123456"))

    def test_int_vira_texto(self):
        self.assertTrue(Pareamento("123456").verificar(123456))

    def test_nao_ascii_nao_explode(self):
        self.assertFalse(Pareamento("123456").verificar("é12345"))

    def test_uso_unico(self):
        p = Pareamento("123456")
        self.assertTrue(p.verificar("123456"))
        with self.assertRaises(Expirado):
            p.verificar("123456")

    def test_bloqueia_depois_de_max_erros_mesmo_com_o_certo(self):
        p = Pareamento("123456", max_tentativas=3)
        for _ in range(3):
            self.assertFalse(p.verificar("111111"))
        with self.assertRaises(Bloqueado):
            p.verificar("123456")

    def test_ttl(self):
        r = Relogio()
        p = Pareamento("123456", ttl=60, relogio=r)
        r.t += 59.9
        self.assertTrue(p.verificar("123456"))
        q = Pareamento("123456", ttl=60, relogio=r)
        r.t += 60
        with self.assertRaises(Expirado):
            q.verificar("123456")

    def test_expirado_vence_bloqueado(self):
        r = Relogio()
        p = Pareamento("1", max_tentativas=1, ttl=10, relogio=r)
        p.verificar("2")
        r.t += 11
        with self.assertRaises(Expirado):
            p.verificar("2")

    def test_hierarquia(self):
        self.assertTrue(issubclass(Bloqueado, PareamentoErro))
        self.assertTrue(issubclass(Expirado, PareamentoErro))
