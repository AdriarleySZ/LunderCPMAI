import unittest
from maquina import Maquina, TransicaoInvalida

T = {"novo": ["rodando", "cancelado"], "rodando": ["ok", "falhou"], "ok": [], "falhou": ["novo"], "cancelado": []}


class O(unittest.TestCase):
    def test_fluxo(self):
        m = Maquina(T, "novo")
        self.assertTrue(m.pode("rodando"))
        self.assertFalse(m.pode("ok"))
        m.ir("rodando")
        m.ir("falhou")
        m.ir("novo")
        self.assertEqual(m.estado, "novo")
        self.assertEqual(m.historico, [("novo", "rodando"), ("rodando", "falhou"), ("falhou", "novo")])

    def test_invalida_nao_altera_nada(self):
        m = Maquina(T, "novo")
        with self.assertRaises(TransicaoInvalida):
            m.ir("ok")
        self.assertEqual(m.estado, "novo")
        self.assertEqual(m.historico, [])

    def test_mesmo_estado_so_se_declarado(self):
        m = Maquina(T, "novo")
        with self.assertRaises(TransicaoInvalida):
            m.ir("novo")

    def test_terminal(self):
        m = Maquina(T, "novo")
        self.assertFalse(m.terminal)
        m.ir("cancelado")
        self.assertTrue(m.terminal)
        with self.assertRaises(TransicaoInvalida):
            m.ir("novo")

    def test_desconhecidos(self):
        with self.assertRaises(ValueError):
            Maquina(T, "xyz")
        with self.assertRaises(ValueError):
            Maquina({"a": ["b"]}, "a")

    def test_copia_do_dict(self):
        d = {"a": ["b"], "b": []}
        m = Maquina(d, "a")
        d["a"].append("a")
        d["b"].append("a")
        self.assertFalse(m.pode("a"))
        m.ir("b")
        self.assertTrue(m.terminal)

    def test_excecao_e_exception(self):
        self.assertTrue(issubclass(TransicaoInvalida, Exception))
