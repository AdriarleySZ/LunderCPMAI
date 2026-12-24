import json
import random
import unittest

from PIL import Image, ImageDraw

from lundercode.cpm.visao import nuvem
from lundercode.cpm.visao.telas import Reconhecedor
from lundercode.cpm.visao.templates import Templates

CAIXA = [.1, .2, .2, .4]


def tela(dx=0, cor="white", icone=True):
    img = Image.new("RGB", (800, 400), (20, 30, 90))
    if icone:
        d = ImageDraw.Draw(img)
        d.polygon([(90 + dx, 150), (120 + dx, 90), (150 + dx, 150)], fill=cor)
        d.rectangle([110 + dx, 130, 130 + dx, 150], fill="red")
    return img


class TesteFase31(unittest.TestCase):
    def setUp(self):
        self.t = Templates()
        self.t.calibrar("camadas", "adesivos", tela(), CAIXA)

    def test_acha_icone_sem_texto(self):
        self.assertEqual(self.t.procurar(tela(dx=6))[0]["nome"], "camadas")
        r = Reconhecedor().reconhecer(tela(), [], self.t)
        self.assertEqual((r["tela"], r["nivel"]), ("adesivos", "media"))

    def test_nao_inventa(self):
        ruido = Image.frombytes("RGB", (800, 400), random.Random(1).randbytes(960000))
        for img in (tela(icone=False), tela(cor=(60, 60, 60)), ruido):
            self.assertEqual(self.t.procurar(img), [])
        with self.assertRaises(ValueError):
            self.t.calibrar("liso", "cores", tela(icone=False), CAIXA)

    def test_icone_ausente_reduz_confianca(self):
        r = Reconhecedor().reconhecer(tela(icone=False), [{"texto": "layers decal"}], self.t)
        self.assertEqual(r["nivel"], "baixa")

    def test_carroceria_respeita_a_vista(self):
        reg = [{"nome": n, "caixa": [0, 0, 1, 1], "confianca": 1}
               for n in ("lateral_esquerda", "lateral_direita")]
        r = nuvem.carroceria(json.dumps({"vista": "lateral_esquerda", "regioes": reg}))
        self.assertEqual([x["nome"] for x in r["regioes"]], ["lateral_esquerda"])
        self.assertIn("lateral_direita", r["nao_visiveis"])
        self.assertEqual(nuvem.carroceria(json.dumps({"regioes": reg}))["regioes"], [])

    def test_camadas_do_plot(self):
        e = {"type": "shape", "color": "#000000", "position": {"x": .5, "y": .5},
             "size": {"w": .2, "h": .2}, "confidence": .9}
        longe = dict(e, position={"x": .9, "y": .9}, size={"w": .1, "h": .1})
        r = nuvem.referencia(json.dumps({"elements": [e, e, longe]}))
        self.assertEqual([x["overlaps"] for x in r["elements"]], [["e2"], ["e1"], []])


if __name__ == "__main__":
    unittest.main()
