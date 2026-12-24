import base64
import io
import json
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from lundercode import comandos, gemini as G, sistema, seguranca  # noqa: E402
from lundercode.config import Config  # noqa: E402
from test_lundercode import Base  # noqa: E402


class Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def sse(*textos):
    linhas = [f'data: {json.dumps({"choices": [{"delta": {"content": t}}]})}\n' for t in textos] + ["data: [DONE]\n"]
    return Resp("".join(linhas).encode())


class TestGemini(unittest.TestCase):
    def novo(self, chave="AIzaTESTE"):
        return G.Gemini(lambda: chave)

    def test_sem_chave(self):
        with self.assertRaises(G.ErroGemini) as c:
            list(self.novo("").conversar("gemini-3.8-flash", [{"role": "user", "content": "oi"}]))
        self.assertIn("chave", str(c.exception))

    def test_stream_e_cabecalhos(self):
        capturado = {}

        def falso(req, timeout=0):
            capturado["req"] = req
            return sse("Olá", ", mundo")
        with mock.patch("urllib.request.urlopen", falso):
            texto = "".join(self.novo().conversar("gemini-3.8-flash", [{"role": "user", "content": "oi", "images": ["/9j/AAAA"]}]))
        self.assertEqual(texto, "Olá, mundo")
        req = capturado["req"]
        self.assertTrue(req.full_url.startswith("https://generativelanguage.googleapis.com/"))
        self.assertNotIn("AIzaTESTE", req.full_url)                      # a chave nunca vai na URL
        self.assertEqual(req.get_header("Authorization"), "Bearer AIzaTESTE")
        corpo = json.loads(req.data)
        self.assertTrue(corpo["stream"])
        self.assertTrue(corpo["messages"][0]["content"][1]["image_url"]["url"].startswith("data:image/jpeg;base64,"))

    def test_erro_429_tem_dica_e_nao_vaza_chave(self):
        def falso(req, timeout=0):
            raise urllib.error.HTTPError(req.full_url, 429, "x", {}, io.BytesIO(b'{"error": {"message": "quota"}}'))
        with mock.patch("urllib.request.urlopen", falso):
            with self.assertRaises(G.ErroGemini) as c:
                list(self.novo().conversar("m", [{"role": "user", "content": "oi"}]))
        self.assertIn("429", str(c.exception))
        self.assertIn("limite", str(c.exception))
        self.assertNotIn("AIzaTESTE", str(c.exception))

    def test_modelos_gratis_primeiro(self):
        lista = {"data": [{"id": "models/gemini-3.1-pro-preview"}, {"id": "models/gemma-x"}, {"id": "models/gemini-3.5-flash-lite"}, {"id": "models/gemini-3.8-flash"}]}
        with mock.patch.object(G.Gemini, "_pedir", return_value=lista):
            nomes = [m["nome"] for m in self.novo().modelos()]
        self.assertEqual(nomes[:2], ["gemini-3.8-flash", "gemini-3.5-flash-lite"])
        self.assertNotIn("gemma-x", nomes)

    def test_gerar_imagem(self):
        png = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 200).decode()
        with mock.patch.object(G.Gemini, "_pedir", return_value={"data": [{"b64_json": png}]}) as p:
            dados, ext = self.novo().gerar_imagem("um dragão azul")
        self.assertEqual(ext, "png")
        self.assertGreater(len(dados), 100)
        self.assertEqual(p.call_args[0][0], "/images/generations")
        with mock.patch.object(G.Gemini, "_pedir", return_value={"data": []}):
            with self.assertRaises(G.ErroGemini):
                self.novo().gerar_imagem("um dragão azul")
        with self.assertRaises(G.ErroGemini):
            self.novo().gerar_imagem("a")


class TestComandoImagem(unittest.TestCase):
    def test_frases(self):
        r = comandos.interpretar("LunderCode, crie uma imagem de um dragão azul")
        self.assertEqual((r["acao"], r["descricao"]), ("gerar_imagem", "um dragão azul"))
        self.assertEqual(comandos.interpretar("desenhe um castelo medieval")["descricao"], "um castelo medieval")
        self.assertEqual(comandos.interpretar("faça um logo para minha loja de café")["descricao"], "minha loja de café")
        for t in ("crie uma imagem docker do meu app", "cria um arquivo", "gere uma imagem"):
            self.assertIsNone(comandos.interpretar(t), t)


class TestSistemaDetalhado(unittest.TestCase):
    def test_campos(self):
        sistema.ler_detalhado()
        r = sistema.ler_detalhado()
        for k in ("cpu", "ram", "disco", "rede", "top", "lundercode", "ram_total"):
            self.assertIn(k, r)
        self.assertIsInstance(r["top"], list)


class TestApiGemini(Base):
    def test_chat_gemini_sem_chave_avisa(self):
        self.app.cfg.atualizar({"gemini_chave": ""})
        req = self.pedir("/api/chat", {"mensagens": [{"role": "user", "content": "oi"}], "motor": "gemini"})
        corpo = req.read().decode()
        self.assertIn("event: erro", corpo)
        self.assertIn("chave Gemini", corpo)

    def test_chat_gemini_stream(self):
        self.app.cfg.atualizar({"gemini_chave": "AIzaTESTE"})
        with mock.patch.object(G.Gemini, "conversar", lambda self_, m, ms, o=None: iter(["Oi", "!"])):
            corpo = self.pedir("/api/chat", {"mensagens": [{"role": "user", "content": "oi"}], "motor": "gemini"}).read().decode()
        self.assertIn("event: meta", corpo)
        self.assertIn('"motor": "gemini"', corpo)
        self.assertIn("Oi", corpo)
        self.app.cfg.atualizar({"gemini_chave": ""})

    def test_chave_mascarada_na_config(self):
        self.app.cfg.atualizar({"gemini_chave": "AIzaSEGREDO"})
        self.assertEqual(json.load(self.pedir("/api/config"))["gemini_chave"], "********")
        self.app.cfg.atualizar({"gemini_chave": ""})

    def test_imagem_sem_chave_e_com_chave(self):
        self.app.cfg.atualizar({"gemini_chave": ""})
        r = json.load(self.pedir("/api/comando", {"texto": "crie uma imagem de um gato"}))
        self.assertEqual(r["acao"], "erro")
        self.assertIn("Gemini", r["msg"])
        self.app.cfg.atualizar({"gemini_chave": "AIzaTESTE"})
        png = b"\x89PNG\r\n\x1a\n" + b"0" * 200
        with mock.patch.object(G.Gemini, "gerar_imagem", return_value=(png, "png")):
            r = json.load(self.pedir("/api/comando", {"texto": "crie uma imagem de um gato"}))
        self.assertEqual(r["acao"], "gerar_imagem")
        self.assertEqual(base64.b64decode(r["imagem"]["b64"]), png)
        self.app.cfg.atualizar({"gemini_chave": ""})

    def test_sistema_detalhe(self):
        r = json.load(self.pedir("/api/sistema?detalhe=1"))
        self.assertIn("top", r)
        self.assertNotIn("top", json.load(self.pedir("/api/sistema")))

    def test_auditoria_avisa_gemini(self):
        self.app.cfg.atualizar({"gemini_chave": "AIzaTESTE"})
        itens = seguranca.auditar(self.app.cfg)
        self.assertTrue(any("Gemini" in i["titulo"] and not i["ok"] for i in itens))
        self.app.cfg.atualizar({"gemini_chave": ""})


if __name__ == "__main__":
    unittest.main()
