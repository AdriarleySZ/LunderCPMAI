"""Interface limpa: sem a grade pontilhada global; ORB e personalização preservados."""

import re
import subprocess
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
CSS = sorted(WEB.glob("*.css"))


class TestSemGradePontilhada(unittest.TestCase):
    def test_nenhum_body_before_pinta_pontos(self):
        achados = []
        for p in CSS:
            for m in re.finditer(r"body\s*::?before\s*\{([^{}]*)\}", p.read_text(encoding="utf-8")):
                if "radial-gradient" in m.group(1):
                    achados.append(p.name)
        self.assertEqual(achados, [])

    def test_camadas_removidas_nao_voltam(self):
        for p in CSS:
            txt = p.read_text(encoding="utf-8")
            self.assertNotIn("radial-gradient(rgba(204, 209, 211, .38) .6px", txt, p.name)
            self.assertNotIn("radial-gradient(rgba(204,209,211,.38) .6px", txt, p.name)
            self.assertNotIn("radial-gradient(1.4px 1.4px at 10% 15%", txt, p.name)

    def test_bundle_tem_chaves_balanceadas(self):
        txt = (WEB / "app.bundle.css").read_text(encoding="utf-8")
        self.assertEqual(txt.count("{"), txt.count("}"))

    def test_orb_continua_com_seus_pontos_e_ligacoes(self):
        js = (WEB / "nucleo.js").read_text(encoding="utf-8")
        for trecho in ("function gerarPontos", "function ligar", "poeira", "miolo"):
            self.assertIn(trecho, js)

    def test_personalizacao_funciona_no_navegador_simulado(self):
        r = subprocess.run(["node", str(Path(__file__).parent / "teste_personalizacao.js")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
