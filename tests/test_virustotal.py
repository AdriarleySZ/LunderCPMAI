"""Testes do VirusTotal (API falsa) e da configuração da chave."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lundercode import virustotal as vt


def resposta(mal=0, sus=0, ok=60):
    return json.dumps({"data": {"attributes": {"last_analysis_stats": {"malicious": mal, "suspicious": sus, "harmless": ok, "undetected": 5}}}}).encode()


class Falso:
    """Troca vt._requisitar: tabela hash -> (status, corpo)."""
    def __init__(self, tabela, padrao=(404, b"{}")):
        self.tabela, self.padrao, self.chamadas = tabela, padrao, []

    def __call__(self, metodo, caminho, chave, corpo=None, tipo=""):
        self.chamadas.append((metodo, caminho, chave))
        for h, r in self.tabela.items():
            if h in caminho:
                return r
        return self.padrao


class Base(unittest.TestCase):
    def setUp(self):
        self._orig = vt._requisitar
        vt.LIMITADOR.intervalo = 0.0

    def tearDown(self):
        vt._requisitar = self._orig


class TestModulo(Base):
    def test_veredictos(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "a.jar"
            f.write_bytes(b"conteudo")
            h = vt.sha256_arquivo(f)
            for (mal, sus), esperado in [((0, 0), "limpo"), ((0, 2), "suspeito"), ((4, 0), "malicioso")]:
                vt._requisitar = Falso({h: (200, resposta(mal, sus))})
                self.assertEqual(vt.verificar_arquivo(f, "K")["estado"], esperado)
            vt._requisitar = Falso({})
            self.assertEqual(vt.verificar_arquivo(f, "K")["estado"], "desconhecido")

    def test_chave_recusada_e_hash_invalido(self):
        vt._requisitar = Falso({}, (401, b"{}"))
        with self.assertRaises(vt.ErroVT):
            vt.consultar("a" * 64, "K")
        with self.assertRaises(vt.ErroVT):
            vt.consultar("../../x", "K")

    def test_so_envia_se_permitido(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "a.jar"
            f.write_bytes(b"novo")
            fake = Falso({})
            vt._requisitar = fake
            vt.verificar_arquivo(f, "K", enviar_se_novo=False)
            self.assertTrue(all(c[0] == "GET" for c in fake.chamadas))


class TestConfig(unittest.TestCase):
    def test_chave_mascarada(self):
        from lundercode.config import Config
        with tempfile.TemporaryDirectory() as tmp:
            c = Config(Path(tmp) / "c.json")
            c.atualizar({"virustotal_chave": "segredo"})
            self.assertEqual(c.publico()["virustotal_chave"], "********")
            self.assertTrue(c["virustotal_exigir"])
            self.assertFalse(c["virustotal_enviar"])


if __name__ == "__main__":
    unittest.main()
