"""Testes da v1.6.0 que continuam válidos: configuração segura, download seguro e vendor."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lundercode import vendor
from lundercode.config import Config


class TestConfigSegura(unittest.TestCase):
    def test_segredos_mascarados_e_arquivo_restrito(self):
        with tempfile.TemporaryDirectory() as tmp:
            c = Config(Path(tmp) / "config.json")
            c.atualizar({"opencode_senha": "abc123", "virustotal_chave": "K"})
            vis = c.publico()
            self.assertEqual(vis["opencode_senha"], "********")
            self.assertEqual(vis["virustotal_chave"], "********")
            c.atualizar({"opencode_senha": "********"})
            self.assertEqual(c["opencode_senha"], "abc123")
            if sys.platform != "win32":
                self.assertEqual((Path(tmp) / "config.json").stat().st_mode & 0o077, 0)

    def test_config_antiga_com_motor_desconhecido_volta_para_o_gemini(self):
        with tempfile.TemporaryDirectory() as tmp:
            arq = Path(tmp) / "config.json"
            arq.write_text(json.dumps({
                "motor": "motor-antigo", "agente_motor": "motor-antigo",
            }), encoding="utf-8")
            c = Config(arq)
            self.assertEqual(c["motor"], "gemini")
            self.assertNotIn("agente_motor", c.publico())
            self.assertNotIn("claude_comando", c.publico())


class TestBaixarSeguro(unittest.TestCase):
    def test_extensao_e_site(self):
        from lundercode import pesquisa
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(pesquisa.ErroPesquisa):
                pesquisa.baixar_seguro("https://github.com/a/b/x.exe", Path(tmp) / "x", {"github.com"}, (".zip",))
            with self.assertRaises(pesquisa.ErroPesquisa):
                pesquisa.baixar_seguro("https://evil.com/x.zip", Path(tmp) / "x", {"github.com"}, (".zip",))
            with self.assertRaises(pesquisa.ErroPesquisa):
                pesquisa.baixar_seguro("http://github.com/x.zip", Path(tmp) / "x", {"github.com"}, (".zip",))


class TestVendor(unittest.TestCase):
    def test_arquivo_adulterado_nao_e_servido(self):
        with tempfile.TemporaryDirectory() as tmp:
            web = Path(tmp)
            (web / "vendor").mkdir()
            bom = b"A" * 600
            (web / "vendor" / "anime.js").write_bytes(bom)
            old = vendor.ARQUIVOS
            vendor.ARQUIVOS = [("https://127.0.0.1:1/x", "anime.js")]
            try:
                vendor.garantir(web)
                h = json.loads((web / "vendor" / "HASHES.json").read_text())
                self.assertEqual(len(h["anime.js"]), 64)
                (web / "vendor" / "anime.js").write_bytes(b"B" * 600)
                vendor.garantir(web)
                self.assertFalse((web / "vendor" / "anime.js").exists())
            finally:
                vendor.ARQUIVOS = old


if __name__ == "__main__":
    unittest.main()
