"""O app inteiro acompanha a cor do fundo: cores do tema viram hsl() ligadas a --matiz/--sat, sem mudar o visual padrão."""

import colorsys
import importlib.util
import re
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("build_css", RAIZ / "ferramentas" / "build_css.py")
build_css = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build_css)

HSL = re.compile(r"hsl\(calc\(var\(--matiz,212\)(?: ([+-]) ([\d.]+))?\) calc\(([\d.]+)% \* var\(--sat,1\)\) ([\d.]+)%(?: / ([\d.]+))?\)")


def avaliar(texto: str, matiz: float = 212, sat: float = 1.0):
    """Valor (r, g, b, alfa) do hsl() gerado, com --matiz e --sat dados."""
    m = HSL.fullmatch(texto)
    assert m, texto
    d = 0 if not m.group(1) else float(m.group(2)) * (1 if m.group(1) == "+" else -1)
    h = ((matiz + d) % 360) / 360
    s = min(1.0, float(m.group(3)) / 100 * sat)
    r, g, b = colorsys.hls_to_rgb(h, float(m.group(4)) / 100, s)
    return round(r * 255), round(g * 255), round(b * 255), float(m.group(5) or 1)


def original(t: str):
    m = build_css.COR.fullmatch(t)
    if m.group(1):
        h = m.group(1)
        h = "".join(c * 2 for c in h) if len(h) == 3 else h
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    return int(m.group(2)), int(m.group(3)), int(m.group(4))


class TestTematizar(unittest.TestCase):
    def test_cores_do_tema_com_padroes_ficam_iguais(self):
        for cor in ("#778DA9", "#415a77", "rgba(56,77,104,.72)", "rgb(120, 141, 169)", "#0af", "#1B263B", "rgba(0,229,255,.4)"):
            out = build_css.tematizar(cor)
            self.assertIn("var(--matiz", out, cor)
            r, g, b, _ = avaliar(out)
            for a, b_ in zip((r, g, b), original(cor.split("(")[0] and cor)):
                self.assertLessEqual(abs(a - b_), 2, cor)

    def test_alfa_e_preservado(self):
        self.assertEqual(avaliar(build_css.tematizar("rgba(56, 77, 104, .72)"))[3], 0.72)

    def test_neutras_e_semanticas_nao_mudam(self):
        for cor in ("#fff", "#000", "#E0E1DD", "rgba(255,255,255,.1)", "#ff6b6b", "#3ddc97", "#ffb454"):
            self.assertEqual(build_css.tematizar(cor), cor, cor)

    def test_paleta_e_urls_nao_sao_tocadas(self):
        css = ":root{--paleta-nevoa:#778DA9;background:url(\"data:image/svg+xml,%3Csvg fill='%23778DA9'%3E\");color:#778DA9}"
        out = build_css.tematizar(css)
        self.assertIn("--paleta-nevoa:#778DA9", out)
        self.assertIn("%23778DA9", out)
        self.assertIn("color:hsl(calc(var(--matiz", out)

    def test_mudar_matiz_muda_a_cor_mantendo_luminosidade(self):
        out = build_css.tematizar("#778DA9")
        azul, laranja = avaliar(out, 212), avaliar(out, 30)
        self.assertGreater(laranja[0], laranja[2])          # vira laranja
        self.assertGreater(azul[2], azul[0])                # padrão continua azul
        la = colorsys.rgb_to_hls(*(v / 255 for v in laranja[:3]))[1]
        lb = colorsys.rgb_to_hls(*(v / 255 for v in azul[:3]))[1]
        self.assertAlmostEqual(la, lb, delta=0.02)

    def test_bundle_nao_tem_cor_do_tema_fixa(self):
        bundle = (RAIZ / "web" / "app.bundle.css").read_text(encoding="utf-8")
        sobra = []
        for m in build_css.COR.finditer(build_css.PROTEGIDO.sub("", bundle)):
            if build_css.tematizar(m.group(0)) != m.group(0):
                sobra.append(m.group(0))
        self.assertEqual(sobra, [])
        self.assertGreater(bundle.count("var(--matiz"), 300)
        self.assertIn("--paleta-nevoa:#778DA9", bundle)

    def test_bundle_esta_em_dia_com_os_fontes(self):
        saida = []
        for nome in build_css.ORDEM:
            txt = (RAIZ / "web" / f"{nome}.css").read_text(encoding="utf-8")
            saida.append(f"/* {nome}.css */\n" + build_css.mini(build_css.tematizar(txt)))
        self.assertEqual("\n".join(saida) + "\n", (RAIZ / "web" / "app.bundle.css").read_text(encoding="utf-8"),
                         "rode: python ferramentas/build_css.py")


if __name__ == "__main__":
    unittest.main()
