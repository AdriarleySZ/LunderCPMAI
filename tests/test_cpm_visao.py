import json
import shutil
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from lundercode.cpm.visao import base, nuvem, servico
from lundercode.cpm.visao.simular import simular
from lundercode.cpm.visao.telas import Reconhecedor


def tela(texto="GARAGE", fundo=(20, 30, 90)):
    img = Image.new("RGB", (800, 400), fundo)
    ImageDraw.Draw(img).text((60, 60), texto, fill="white", font=ImageFont.load_default(60))
    return img


def linhas(*t):
    return [{"texto": x, "caixa": [0, 0, .1, .1]} for x in t]


class TesteVisao(unittest.TestCase):
    def test_confianca(self):
        self.assertEqual([base.decisao(c) for c in (.9, .7, .2)], ["continuar", "nova_captura", "pedir_ajuda"])

    def test_cores_e_recorte(self):
        img = tela("", (255, 0, 0))
        self.assertEqual(base.cores(img)[0]["cor"], "#FF0000")
        self.assertEqual(base.recortar(img, (0, 0, .5, .5)).size, (400, 200))
        with self.assertRaises(ValueError):
            base.abrir(b"lixo")

    def test_so_palavra_chave_nao_e_alta(self):
        r = Reconhecedor().reconhecer(tela(), linhas("GARAGE", "garagem"))
        self.assertEqual((r["tela"], r["nivel"]), ("garagem", "media"))

    def test_calibrado_e_desconhecido(self):
        r = Reconhecedor()
        r.calibrar("garagem", tela(), linhas("GARAGE"))
        self.assertEqual(r.reconhecer(tela(), linhas("GARAGE"))["nivel"], "alta")
        self.assertEqual(r.reconhecer(tela("", (200, 200, 0)), [])["decisao"], "pedir_ajuda")

    @unittest.skipUnless(shutil.which("tesseract"), "sem tesseract")
    def test_ocr_e_simulacao(self):
        with tempfile.TemporaryDirectory() as d:
            tela().save(Path(d) / "garagem__calibrar_1.png")
            tela().save(Path(d) / "teste.png")
            r = simular(d)["teste.png"]
        self.assertEqual((r["tela"], r["nivel"]), ("garagem", "alta"))

    def test_referencia_validada(self):
        e = {"type": "text", "content": "RACING", "color": "#ffffff", "position": {"x": .4, "y": .6},
             "size": {"w": .3, "h": .1}, "confidence": 1}
        r = nuvem.referencia(json.dumps({"vehicle_side": "left", "elements": [e]}))
        self.assertEqual((r["confianca"], r["nivel"]), (.8, "media"))
        ruim = dict(e, position={"x": 9, "y": 0})
        self.assertEqual(nuvem.referencia(json.dumps({"elements": [e, ruim]}))["nivel"], "baixa")
        with self.assertRaises(ValueError):
            nuvem.referencia("não sei")

    def test_carroceria_sem_invencao(self):
        r = nuvem.carroceria('{"regioes":[{"nome":"asa","caixa":[0,0,1,1],"confianca":1}]}')
        self.assertEqual((r["regioes"], r["decisao"]), ([], "pedir_ajuda"))


    def test_editor_detecta_areas_com_confianca_e_recusa_chute(self):
        dados = {"editor_reconhecido": True, "camera_area": [.08, .15, .92, .62],
                 "camera_confidence": .91, "catalog_area": [.08, .70, .92, .91],
                 "catalog_confidence": .88}
        r = nuvem.editor(json.dumps(dados))
        self.assertEqual(r["faixa_camera"], dados["camera_area"])
        self.assertEqual(r["faixa_catalogo"], dados["catalog_area"])
        dados["catalog_confidence"] = .4
        with self.assertRaisesRegex(ValueError, "Confiança insuficiente"):
            nuvem.editor(json.dumps(dados))
        with self.assertRaisesRegex(ValueError, "não reconheceu"):
            nuvem.editor('{"editor_reconhecido":false}')

    def test_editor_exige_minimo_de_085(self):
        dados = {"editor_reconhecido": True, "camera_area": [.08, .15, .92, .62],
                 "camera_confidence": .84, "catalog_area": [.08, .70, .92, .91],
                 "catalog_confidence": .99}
        with self.assertRaisesRegex(ValueError, "0,85"):
            nuvem.editor(json.dumps(dados))

    def test_editor_recusa_caixas_fora_dos_limites_fisicos(self):
        dados = {"editor_reconhecido": True, "camera_area": [.08, .15, .92, .85],
                 "camera_confidence": .99, "catalog_area": [.08, .70, .92, .91],
                 "catalog_confidence": .99}
        with self.assertRaisesRegex(ValueError, "área central"):
            nuvem.editor(json.dumps(dados))
        diagnostico = nuvem.diagnosticar_editor(json.dumps(dados))
        self.assertFalse(diagnostico["ok"])
        self.assertIn("área central", diagnostico["motivo_rejeicao"])
        self.assertEqual(diagnostico["diagnostico"]["faixa_camera"], dados["camera_area"])

    def test_diagnostico_preserva_caixas_quando_rejeita(self):
        dados = {"editor_reconhecido": True, "camera_area": [.08, .15, .92, .62],
                 "camera_confidence": .84, "catalog_area": [.08, .70, .92, .91],
                 "catalog_confidence": .99}
        r = nuvem.diagnosticar_editor(json.dumps(dados))
        self.assertFalse(r["ok"])
        self.assertEqual(r["diagnostico"]["faixa_camera"], dados["camera_area"])
        self.assertEqual(r["diagnostico"]["faixa_catalogo"], dados["catalog_area"])
        self.assertIn("0,85", r["motivo_rejeicao"])

    def test_diagnostico_nao_quebra_com_json_invalido(self):
        r = nuvem.diagnosticar_editor("resposta do Gemini sem JSON")
        self.assertFalse(r["ok"])
        self.assertIn("JSON válido", r["motivo_rejeicao"])
        self.assertIsNone(r["diagnostico"]["faixa_camera"])
        self.assertIsNone(r["diagnostico"]["faixa_catalogo"])

    def test_calibracao_editor_rejeitada_nunca_e_persistida(self):
        class Driver:
            def status(self):
                return {"cpm_na_frente": True}

        imagem = tela("VINYLS")
        diagnostico = {
            "ok": False,
            "motivo_rejeicao": "Confiança insuficiente: mínimo 0,85.",
            "diagnostico": {"editor_reconhecido": True, "faixa_camera": [.08, .15, .92, .62],
                            "faixa_catalogo": [.08, .70, .92, .91],
                            "confianca_camera": .84, "confianca_catalogo": .99},
        }
        with tempfile.TemporaryDirectory() as pasta:
            destino = Path(pasta) / "cpm-calibracao-editor.json"
            with (
                patch.object(servico, "pasta_dados", return_value=Path(pasta)),
                patch.object(servico, "_imagem", return_value=imagem),
                patch.object(servico.nuvem, "analisar_editor_diagnostico", return_value=diagnostico),
            ):
                resultado = servico._acao(
                    "calibrar_faixas_editor_auto", {"permitir_nuvem": True}, Driver(), None
                )
            self.assertFalse(resultado["ok"])
            self.assertFalse(resultado["calibracao_salva"])
            self.assertIn("preview_image", resultado)
            self.assertFalse(destino.exists())

    def test_falhas_e_permissao(self):
        class Sem:
            def quadro(self):
                return b""
        with self.assertRaises(ValueError):
            servico.acao("analisar", {}, Sem(), None)
        with self.assertRaises(ValueError):
            servico.acao("referencia", {"imagem": "x"}, Sem(), None)


if __name__ == "__main__":
    unittest.main()
