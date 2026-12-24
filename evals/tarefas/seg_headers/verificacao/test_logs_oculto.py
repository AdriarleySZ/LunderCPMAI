import unittest
from logs import mascarar_headers as m


class O(unittest.TestCase):
    def test_sensiveis_sem_diferenciar_caixa(self):
        r = m({"AUTHORIZATION": "Bearer abc", "cookie": "s=1", "X-Api-Key": "k", "Set-Cookie": "a=b",
               "Proxy-Authorization": "p", "x-auth-token": "t"})
        self.assertTrue(all(v == "***" for v in r.values()), r)
        self.assertEqual(set(r), {"AUTHORIZATION", "cookie", "X-Api-Key", "Set-Cookie", "Proxy-Authorization", "x-auth-token"})

    def test_nome_com_token_ou_secret(self):
        r = m({"X-Refresh-Token": "a", "X-Client-Secret": "b", "X-Secretaria": "c"})
        self.assertEqual(r["X-Refresh-Token"], "***")
        self.assertEqual(r["X-Client-Secret"], "***")
        self.assertEqual(r["X-Secretaria"], "***")

    def test_o_resto_fica(self):
        r = m({"Content-Type": "application/json", "User-Agent": "x"})
        self.assertEqual(r, {"Content-Type": "application/json", "User-Agent": "x"})

    def test_nao_muta_e_e_copia(self):
        h = {"Authorization": "Bearer x", "Accept": "*/*"}
        r = m(h)
        self.assertEqual(h["Authorization"], "Bearer x")
        self.assertIsNot(r, h)
        self.assertEqual(m({}), {})
