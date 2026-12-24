"""1.18.1 — o combo do 9Router vira a IA padrão do chat (antes só aparecia na lista)."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import os as _os
_os.environ.setdefault("LUNDERCODE_DETECTAR_9ROUTER", "0")
from lundercode import roteador9  # noqa: E402
from tests.test_v1171 import Roteador9Falso, config_temporaria  # noqa: E402

FABRICA = ("", "opencode/deepseek-v4.1-flash-free")


class TestModeloPadraoDoChat(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.r9 = Roteador9Falso()
        self.addCleanup(self.r9.fechar)
        self.cfg = config_temporaria(self.tmp.name, router9_url=self.r9.url)

    def test_modelo_de_fabrica_vira_o_combo(self):
        modelo, aviso = roteador9.escolher_modelo_chat(self.cfg, FABRICA[1], FABRICA)
        self.assertEqual(modelo, "9router/arsenal")
        self.assertEqual(aviso, "")

    def test_modelo_vazio_vira_o_combo(self):
        self.assertEqual(roteador9.escolher_modelo_chat(self.cfg, "", FABRICA)[0], "9router/arsenal")

    def test_escolha_manual_e_respeitada(self):
        modelo, _ = roteador9.escolher_modelo_chat(self.cfg, "opencode/outro-modelo", FABRICA)
        self.assertEqual(modelo, "opencode/outro-modelo")

    def test_ajuste_desligado_mantem_o_modelo_de_fabrica(self):
        self.cfg.atualizar({"router9_padrao_chat": False})
        self.assertEqual(roteador9.escolher_modelo_chat(self.cfg, FABRICA[1], FABRICA)[0], FABRICA[1])

    def test_router9_nao_usado_nao_mexe_em_nada(self):
        self.cfg.atualizar({"router9_ativo": "nao"})
        modelo, aviso = roteador9.escolher_modelo_chat(self.cfg, FABRICA[1], FABRICA)
        self.assertEqual((modelo, aviso), (FABRICA[1], ""))

    def test_combo_inexistente_cai_no_de_fabrica_com_aviso(self):
        self.cfg.atualizar({"router9_combo": "nao-existe"})
        modelo, aviso = roteador9.escolher_modelo_chat(self.cfg, FABRICA[1], FABRICA)
        self.assertEqual(modelo, FABRICA[1])
        self.assertIn("nao-existe", aviso)

    def test_9router_fora_do_ar_cai_no_de_fabrica_com_aviso(self):
        self.cfg.atualizar({"router9_url": "http://127.0.0.1:1/v1"})
        modelo, aviso = roteador9.escolher_modelo_chat(self.cfg, FABRICA[1], FABRICA)
        self.assertEqual(modelo, FABRICA[1])
        self.assertTrue(aviso)


if __name__ == "__main__":
    unittest.main()
