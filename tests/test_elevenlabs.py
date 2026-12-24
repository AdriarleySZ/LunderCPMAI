"""ElevenLabs (clonagem e síntese de voz): servidor da nuvem falso local, sem internet."""

import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lundercode import elevenlabs  # noqa: E402
from lundercode.config import Config  # noqa: E402


class FalsaNuvem(BaseHTTPRequestHandler):
    pedidos = []

    def log_message(self, *a):
        pass

    def _json(self, dados, codigo=200):
        corpo = json.dumps(dados).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def _corpo(self):
        return self.rfile.read(int(self.headers.get("Content-Length") or 0))

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        FalsaNuvem.pedidos.append(("GET", u.path, dict(self.headers), b""))
        if u.path == "/voices":
            self._json({"voices": [{"voice_id": "v1", "name": "Minha voz", "category": "cloned"}]})
            return
        self._json({"erro": "rota falsa"}, 404)

    def do_POST(self):
        corpo = self._corpo()
        FalsaNuvem.pedidos.append(("POST", self.path, dict(self.headers), corpo))
        if self.path == "/voices/add":
            self._json({"voice_id": "v_novo"})
            return
        if self.path.startswith("/text-to-speech/"):
            self.send_response(200)
            self.send_header("Content-Type", "audio/mpeg")
            self.send_header("Content-Length", "7")
            self.end_headers()
            self.wfile.write(b"ID3fake")
            return
        self._json({"erro": "rota falsa"}, 404)

    def do_DELETE(self):
        FalsaNuvem.pedidos.append(("DELETE", self.path, dict(self.headers), b""))
        self._json({"status": "ok"})


class BaseEleven(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), FalsaNuvem)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.nuvem = "http://127.0.0.1:" + str(cls.srv.server_address[1])
        cls.antes = os.environ.get("LUNDERCODE_ELEVENLABS")
        os.environ["LUNDERCODE_ELEVENLABS"] = cls.nuvem

    @classmethod
    def tearDownClass(cls):
        if cls.antes is None:
            os.environ.pop("LUNDERCODE_ELEVENLABS", None)
        else:
            os.environ["LUNDERCODE_ELEVENLABS"] = cls.antes
        cls.srv.shutdown()
        cls.srv.server_close()


class TestElevenLabs(BaseEleven):
    def setUp(self):
        FalsaNuvem.pedidos.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = Config(Path(self.tmp.name) / "config.json")
        self.cfg.atualizar({"voz_clone_chave": "xi-teste", "voz_clone_id": "", "voz_clone_nome": "",
                            "voz_clone_consentimento": ""})

    def tearDown(self):
        self.tmp.cleanup()

    def test_clonar_exige_consentimento(self):
        with self.assertRaises(elevenlabs.ErroElevenLabs) as ctx:
            elevenlabs.clonar_voz("x", [(b"a" * 5000, "audio/wav")], self.cfg, False)
        self.assertEqual(ctx.exception.codigo, 400)
        self.assertFalse(FalsaNuvem.pedidos)

    def test_clonar_exige_chave(self):
        self.cfg.atualizar({"voz_clone_chave": ""})
        with self.assertRaises(elevenlabs.ErroElevenLabs) as ctx:
            elevenlabs.clonar_voz("x", [(b"a" * 5000, "audio/wav")], self.cfg, True)
        self.assertEqual(ctx.exception.codigo, 400)

    def test_clonar_sintetizar_e_apagar(self):
        r = elevenlabs.clonar_voz("Minha voz", [(b"RIFF" + b"a" * 10000, "audio/wav")], self.cfg, True)
        self.assertEqual(r["voz_id"], "v_novo")
        self.assertEqual(self.cfg["voz_clone_id"], "v_novo")
        self.assertTrue(self.cfg["voz_clone_consentimento"])
        envio = next(p for p in FalsaNuvem.pedidos if p[1] == "/voices/add")
        self.assertEqual({k.lower(): v for k, v in envio[2].items()}.get("xi-api-key"), "xi-teste")
        self.assertIn(b'name="files"', envio[3])
        self.assertIn(b'filename="amostra.wav"', envio[3])

        self.assertTrue(elevenlabs.pronto(self.cfg))
        audio, mime = elevenlabs.sintetizar("hello", self.cfg)
        self.assertEqual((audio, mime), (b"ID3fake", "audio/mpeg"))
        tts = next(p for p in FalsaNuvem.pedidos if p[1].startswith("/text-to-speech/v_novo"))
        corpo = json.loads(tts[3])
        self.assertEqual(corpo["text"], "hello")
        self.assertEqual(corpo["model_id"], "eleven_flash_v2_5")

        elevenlabs.apagar_voz(self.cfg)
        self.assertEqual(self.cfg["voz_clone_id"], "")
        self.assertFalse(elevenlabs.pronto(self.cfg))
        self.assertTrue(any(p[0] == "DELETE" and p[1] == "/voices/v_novo" for p in FalsaNuvem.pedidos))

    def test_sem_voz_configurada_nao_sintetiza(self):
        self.assertFalse(elevenlabs.pronto(self.cfg))
        with self.assertRaises(elevenlabs.ErroElevenLabs) as ctx:
            elevenlabs.sintetizar("oi", self.cfg)
        self.assertEqual(ctx.exception.codigo, 400)
        self.assertFalse(FalsaNuvem.pedidos)

    def test_listar_vozes(self):
        vozes = elevenlabs.listar_vozes(self.cfg)
        self.assertEqual(vozes[0]["id"], "v1")
        self.assertEqual(vozes[0]["nome"], "Minha voz")



class TestTtsComElevenLabs(BaseEleven):
    """/api/tts de verdade (servidor HTTP da LunderCode) falando com a ElevenLabs falsa."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        from test_lundercode import Base
        Base.setUpClass.__func__(cls)

    @classmethod
    def tearDownClass(cls):
        from test_lundercode import Base
        Base.tearDownClass.__func__(cls)
        super().tearDownClass()

    pedir = None  # preenchido abaixo

    def setUp(self):
        FalsaNuvem.pedidos.clear()
        self.app.cfg.atualizar({"voz_natural": False, "tts_url": "", "tts_modelo": "",
                                "voz_clone_chave": "xi-teste", "voz_clone_id": "v_fixa"})

    def tearDown(self):
        self.app.cfg.atualizar({"voz_clone_chave": "", "voz_clone_id": ""})

    def test_tts_usa_a_elevenlabs_quando_configurada(self):
        r = self.pedir("/api/tts", {"texto": "olá"})
        self.assertEqual(r.read(), b"ID3fake")
        self.assertEqual(r.headers["Content-Type"], "audio/mpeg")
        self.assertTrue(any(p[1].startswith("/text-to-speech/v_fixa") for p in FalsaNuvem.pedidos))

    def test_tts_sem_elevenlabs_nem_voz_natural_continua_dizendo_que_nao_ha_voz(self):
        import urllib.error
        self.app.cfg.atualizar({"voz_clone_id": ""})
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.pedir("/api/tts", {"texto": "olá"})
        self.assertEqual(ctx.exception.code, 404)
        self.assertFalse(FalsaNuvem.pedidos)


def _ligar_pedir():
    from test_lundercode import Base
    TestTtsComElevenLabs.pedir = Base.pedir


_ligar_pedir()


if __name__ == "__main__":
    unittest.main()
