import unittest
from gabarito import renderizar as r


class O(unittest.TestCase):
    def test_basico_e_str(self):
        self.assertEqual(r("{a}-{b}", {"a": 1, "b": 2.5}), "1-2.5")

    def test_faltando_fica(self):
        self.assertEqual(r("oi {faltando}!", {}), "oi {faltando}!")

    def test_chaves_literais(self):
        self.assertEqual(r("{{nome}}", {"nome": "x"}), "{nome}")
        self.assertEqual(r("json: {{\"a\": {a}}}", {"a": 1}), 'json: {"a": 1}')

    def test_caminho_com_ponto(self):
        self.assertEqual(r("{u.nome}", {"u": {"nome": "Bia"}}), "Bia")
        self.assertEqual(r("{u.x.y}", {"u": {"nome": "Bia"}}), "{u.x.y}")

    def test_uma_passada(self):
        self.assertEqual(r("{x}", {"x": "{y}", "y": "!"}), "{y}")

    def test_sem_atributos(self):
        self.assertEqual(r("{a.upper}", {"a": "oi"}), "{a.upper}")
        self.assertEqual(r("{__class__}", {}), "{__class__}")
