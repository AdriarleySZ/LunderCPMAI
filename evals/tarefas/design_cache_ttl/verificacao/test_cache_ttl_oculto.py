import unittest
from cache_ttl import CacheTTL


class R:
    t = 100.0

    def __call__(self):
        return self.t


class O(unittest.TestCase):
    def setUp(self):
        self.r = R()

    def test_expira_no_limite(self):
        c = CacheTTL(10, self.r)
        c.set("a", 1)
        self.r.t += 9.9
        self.assertEqual(c.get("a"), 1)
        self.r.t += 0.1
        self.assertEqual(c.get("a", "x"), "x")

    def test_ttl_por_item(self):
        c = CacheTTL(10, self.r)
        c.set("curto", 1, ttl=2)
        c.set("longo", 2)
        self.r.t += 3
        self.assertNotIn("curto", c)
        self.assertIn("longo", c)

    def test_len_so_conta_validos(self):
        c = CacheTTL(5, self.r)
        c.set("a", 1)
        c.set("b", 2)
        self.r.t += 5
        c.set("c", 3)
        self.assertEqual(len(c), 1)

    def test_none_e_valor(self):
        c = CacheTTL(5, self.r)
        c.set("a", None)
        self.assertIsNone(c.get("a", "padrao"))
        self.assertIn("a", c)

    def test_regravar_renova(self):
        c = CacheTTL(10, self.r)
        c.set("a", 1)
        self.r.t += 8
        c.set("a", 2)
        self.r.t += 8
        self.assertEqual(c.get("a"), 2)

    def test_delete(self):
        c = CacheTTL(10, self.r)
        c.set("a", 1)
        self.assertTrue(c.delete("a"))
        self.assertFalse(c.delete("a"))

    def test_max_itens_descarta_o_mais_antigo(self):
        c = CacheTTL(100, self.r, max_itens=2)
        c.set("a", 1)
        self.r.t += 1
        c.set("b", 2)
        self.r.t += 1
        c.set("c", 3)
        self.assertNotIn("a", c)
        self.assertEqual(len(c), 2)

    def test_max_itens_prefere_descartar_expirados(self):
        c = CacheTTL(100, self.r, max_itens=2)
        c.set("curto", 1, ttl=1)
        c.set("b", 2)
        self.r.t += 2
        c.set("c", 3)
        self.assertEqual(c.get("b"), 2)
        self.assertEqual(c.get("c"), 3)

    def test_regravar_chave_existente_nao_expulsa_ninguem(self):
        c = CacheTTL(100, self.r, max_itens=2)
        c.set("a", 1)
        c.set("b", 2)
        c.set("a", 9)
        self.assertEqual((c.get("a"), c.get("b")), (9, 2))

    def test_validacoes(self):
        for kw in ({"ttl": 0}, {"ttl": -1}, {"ttl": 5, "max_itens": 0}):
            with self.assertRaises(ValueError):
                CacheTTL(**kw)
