"""1.18.1 — personalidade em SQLite: persona, humor calculado e lembranças por pessoa."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lundercode.personalidade import Personalidade  # noqa: E402


class TestPersonalidade(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.p = Personalidade(Path(self.tmp.name) / "p.db")

    def test_persona_padrao_e_personalizada(self):
        self.assertIn("curioso", self.p.bloco_prompt("ana", "oi"))
        self.p.definir("tracos", "sarcástica e leal")
        self.assertIn("sarcástica e leal", self.p.bloco_prompt("ana", "oi"))

    def test_humor_segue_os_resultados_reais(self):
        self.assertEqual(self.p.humor("ana"), "neutro")
        for _ in range(4):
            self.p.registrar("ana", "faça o site", True)
        self.assertEqual(self.p.humor("ana"), "animado")
        self.p.registrar("ana", "corrija o bug", False)
        self.assertEqual(self.p.humor("ana"), "focado")
        self.p.registrar("ana", "tente de novo", False)
        self.p.registrar("ana", "mais uma vez", False)
        self.assertEqual(self.p.humor("ana"), "frustrado")

    def test_lembra_nome_e_pedidos_explicitos(self):
        self.p.registrar("ana", "oi, meu nome é Ana", True)
        self.p.registrar("ana", "lembre que eu prefiro Python com type hints", True)
        bloco = self.p.bloco_prompt("ana", "escreva um script em Python")
        self.assertIn("O nome da pessoa é Ana", bloco)
        self.assertIn("prefiro Python com type hints", bloco)

    def test_lembrancas_sao_separadas_por_pessoa(self):
        self.p.registrar("ana", "meu nome é Ana", True)
        self.assertNotIn("Ana", self.p.bloco_prompt("bruno", "oi"))

    def test_nao_inventa_lembranca_e_nao_duplica(self):
        self.assertNotIn("Você sabe desta pessoa", self.p.bloco_prompt("zeca", "oi"))
        self.p.lembrar("ana", "gosta de café")
        self.p.lembrar("ana", "gosta de café")
        self.assertEqual(len(self.p.lembrancas("ana", "café")), 1)

    def test_esquecer_tudo_apaga_o_que_sabe(self):
        self.p.registrar("ana", "meu nome é Ana", True)
        self.p.registrar("ana", "esqueça tudo", True)
        self.assertEqual(self.p.lembrancas("ana"), [])
        self.assertEqual(self.p.humor("ana"), "neutro")

    def test_persiste_no_disco(self):
        self.p.lembrar("ana", "usa Windows 11")
        outra = Personalidade(Path(self.tmp.name) / "p.db")
        self.assertEqual(outra.lembrancas("ana", "windows")[0]["texto"], "usa Windows 11")

    def test_prompt_proibe_fingir_sentimento_real(self):
        self.assertIn("não diga que sente emoções reais", self.p.bloco_prompt("ana", "oi"))


if __name__ == "__main__":
    unittest.main()
