"""Testes reais da ponte do celular: pareamento, limites, mensagens, ações e HTTPS."""
import json
import ssl
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from lundercode import celular
from lundercode.config import Config
from lundercode.servidor import Aplicativo, criar_servidor


class ConfigFalsa:
    def __init__(self, pasta: Path, https: bool = False):
        self.arquivo = pasta / "config.json"
        self.https = https

    def get(self, chave, padrao=None):
        return {"celular_porta": 0, "celular_https": self.https}.get(chave, padrao)


class BaseCelular(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.pasta = Path(self.tmp.name)
        self.web = Path(__file__).resolve().parents[1] / "web"

    def tearDown(self):
        self.tmp.cleanup()

    def ponte(self, https=False):
        p = celular.PonteCelular(ConfigFalsa(self.pasta, https), self.web)
        self.addCleanup(p.parar)
        return p

    def pareado(self, p):
        codigo = p.novo_codigo()["codigo"]
        r = p.parear(codigo, "teste", "127.0.0.1")
        self.assertTrue(r["ok"])
        return r["token"]


class TestPareamento(BaseCelular):
    def test_codigo_temporario_e_unico(self):
        p = self.ponte()
        codigo = p.novo_codigo()["codigo"]
        self.assertRegex(codigo, r"^\d{6}$")
        with self.assertRaises(celular.ErroCelular) as e:
            p.parear("000000" if codigo != "000000" else "111111", "x", "127.0.0.1")
        self.assertEqual(e.exception.codigo, 401)
        token = p.parear(codigo, "celular do teste", "127.0.0.1")["token"]
        self.assertGreater(len(token), 30)
        with self.assertRaises(celular.ErroCelular):
            p.parear(codigo, "de novo", "127.0.0.1")
        self.assertEqual(p.estado()["dispositivos"], 1)
        self.assertTrue(p.desconectar(token)["ok"])
        self.assertEqual(p.estado()["dispositivos"], 0)

    def test_token_invalido_nao_recebe_mao(self):
        p = self.ponte()
        with self.assertRaises(celular.ErroCelular) as e:
            p.receber_mao("token-falso", {"x": 0.2, "y": 0.2})
        self.assertEqual(e.exception.codigo, 401)


class TestMensagens(BaseCelular):
    def test_rejeita_coordenadas_e_tipos_invalidos(self):
        p = self.ponte()
        token = self.pareado(p)
        for corpo in ({"x": 2, "y": 0.2}, {"x": -0.1, "y": 0.2},
                      {"x": "a", "y": 0.2}, {"x": 0.2, "y": 3}):
            with self.assertRaises(celular.ErroCelular):
                p.receber_mao(token, corpo)
        p.receber_mao(token, {"x": 0.25, "y": 0.75, "pinca": True, "aberta": False,
                              "confianca": 0.9, "ativa": True})
        mao = p.estado()["mao"]
        self.assertAlmostEqual(mao["x"], 0.25)
        self.assertAlmostEqual(mao["y"], 0.75)
        self.assertTrue(mao["pinca"])
        self.assertTrue(mao["ativa"])
        p.receber_mao(token, {"x": 0.3, "y": 0.7, "pinca": False, "ativa": False})
        self.assertFalse(p.estado()["mao"]["ativa"])

    def test_limite_de_frequencia(self):
        p = self.ponte()
        token = self.pareado(p)
        aceitos = 0
        limite = None
        for _ in range(120):
            try:
                p.receber_mao(token, {"x": 0.5, "y": 0.5, "pinca": False})
                aceitos += 1
            except celular.ErroCelular as e:
                limite = e.codigo
                break
        self.assertLessEqual(aceitos, 100)
        self.assertEqual(limite, 429)


class TestAcoesEObjetos(BaseCelular):
    def test_acao_interna_e_desconhecida(self):
        p = self.ponte()
        r = p.executar_acao("interno:chat")
        self.assertTrue(r["ok"])
        self.assertEqual(r["tipo"], "interno")
        self.assertEqual(r["pagina"], "chat")
        with self.assertRaises(celular.ErroCelular) as e:
            p.executar_acao("app:nao-existe")
        self.assertEqual(e.exception.codigo, 403)

    def test_atalhos_customizados_sao_validados(self):
        p = self.ponte()
        executavel = str(Path(sys.executable).resolve())
        lista = [
            {"id": "custom:python", "nome": "Python de teste", "tipo": "app",
             "caminho": executavel, "args": ["-c", "print(1)"], "sensivel": True},
            {"id": "custom:config", "nome": "Configurações", "tipo": "uri",
             "caminho": "ms-settings:", "sensivel": False},
        ]
        r = p.salvar_acoes(lista)
        self.assertTrue(r["ok"])
        ids = [a["id"] for a in p.acoes()]
        self.assertIn("custom:python", ids)
        self.assertIn("custom:config", ids)
        self.assertTrue((self.pasta / "celular" / "acoes.json").is_file())
        with self.assertRaises(celular.ErroCelular):
            p.salvar_acoes([{"id": "custom:ruim", "nome": "Ruim", "tipo": "app",
                             "caminho": "relativo.exe"}])
        with self.assertRaises(celular.ErroCelular):
            p.salvar_acoes([{"id": "custom:a", "nome": "A", "tipo": "app", "caminho": executavel},
                            {"id": "custom:a", "nome": "B", "tipo": "app", "caminho": executavel}])

    def test_acao_sensivel_pede_confirmacao(self):
        p = self.ponte()
        p.salvar_acoes([{"id": "custom:teste", "nome": "Teste", "tipo": "app",
                         "caminho": str(Path(sys.executable).resolve()), "sensivel": True}])
        r = p.executar_acao("custom:teste")
        self.assertFalse(r["ok"])
        self.assertTrue(r["precisa_confirmar"])

    def test_objeto_transferido_e_confirmado(self):
        p = self.ponte()
        token = self.pareado(p)
        r = p.transferir("Projeto X", "Cartão do projeto", "projeto")
        self.assertTrue(r["ok"])
        oid = r["objeto"]["id"]
        pendentes = p.objetos_pendentes(token)["objetos"]
        self.assertEqual(len(pendentes), 1)
        self.assertEqual(pendentes[0]["titulo"], "Projeto X")
        self.assertTrue(p.confirmar_objeto(token, oid)["ok"])
        self.assertEqual(p.objetos_pendentes(token)["objetos"], [])


class TestApiPrincipal(BaseCelular):
    def test_rota_do_pc_exige_token_e_responde(self):
        cfg = Config(self.pasta / "config.json")
        app = Aplicativo(self.web, cfg)
        app.mobile_only = False
        srv = criar_servidor(app, 0)
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        self.addCleanup(lambda: (srv.shutdown(), srv.server_close()))
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        req = urllib.request.Request(base + "/api/celular")
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(req, timeout=4)
        self.assertEqual(e.exception.code, 401)
        req = urllib.request.Request(base + "/api/celular", headers={"X-LunderCode-Token": app.token})
        with urllib.request.urlopen(req, timeout=4) as r:
            dados = json.loads(r.read().decode("utf-8"))
            self.assertFalse(dados["ativo"])
            self.assertGreaterEqual(len(dados["acoes"]), 10)
        corpo = json.dumps({"acao": "codigo"}).encode("utf-8")
        req = urllib.request.Request(base + "/api/celular", data=corpo,
                                     headers={"X-LunderCode-Token": app.token,
                                              "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=4) as r:
            dados = json.loads(r.read().decode("utf-8"))
            self.assertRegex(dados["codigo"], r"^\d{6}$")


class TestServidorHttp(BaseCelular):
    def pedir(self, base, caminho, dados=None, token="", contexto=None):
        headers = {}
        corpo = None
        if dados is not None:
            corpo = json.dumps(dados).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if token:
            headers["X-Celular-Token"] = token
        req = urllib.request.Request(base + caminho, data=corpo, headers=headers)
        return urllib.request.urlopen(req, timeout=4, context=contexto)

    def test_pagina_e_fluxo_http(self):
        p = self.ponte()
        estado = p.iniciar(host="127.0.0.1", porta=0, https=False)
        base = f"http://127.0.0.1:{estado['porta']}"
        with self.pedir(base, "/celular") as r:
            html = r.read().decode("utf-8")
            self.assertEqual(r.status, 200)
            self.assertIn("LunderCode", html)
            self.assertIn("/celular.js", html)
        with self.pedir(base, "/gestos.js") as r:
            self.assertIn("detectarGesto", r.read().decode("utf-8"))
        with self.pedir(base, "/api/celular/parear", {"codigo": estado["codigo"]}) as r:
            token = json.loads(r.read().decode("utf-8"))["token"]
        with self.pedir(base, "/api/celular/mao", {"x": 0.4, "y": 0.6, "pinca": True}, token) as r:
            self.assertEqual(r.status, 200)
        self.assertTrue(p.estado()["mao"]["pinca"])
        with self.assertRaises(urllib.error.HTTPError) as e:
            self.pedir(base, "/api/celular/mao", {"x": 0.4, "y": 0.6})
        self.assertEqual(e.exception.code, 401)
        p.transferir("Teste", "objeto", "cartao")
        with self.pedir(base, "/api/celular/objetos", token=token) as r:
            dados = json.loads(r.read().decode("utf-8"))
            self.assertEqual(len(dados["objetos"]), 1)
            oid = dados["objetos"][0]["id"]
        with self.pedir(base, "/api/celular/confirmar", {"id": oid}, token) as r:
            self.assertTrue(json.loads(r.read().decode("utf-8"))["ok"])

    def test_living_core_pareamento_estado_e_mensagem(self):
        p = self.ponte()
        p.ao_living_estado = lambda: {"tarefas": [{"id": "abc123", "objetivo": "Criar uma tela", "estado": "running", "etapas": 2}], "tem_tarefa_ativa": True}
        p.ao_living_mensagem = lambda texto, historico: {"texto": "Resposta de teste: " + texto}
        estado = p.iniciar(host="127.0.0.1", porta=0, https=False)
        base = f"http://127.0.0.1:{estado['porta']}"
        with self.pedir(base, "/living-core") as r:
            html = r.read().decode("utf-8")
            self.assertEqual(r.status, 200)
            self.assertIn("Living Core", html)
            self.assertIn("/living-core.js", html)
            self.assertIn("microphone=(self)", r.headers.get("Permissions-Policy", ""))
        with self.pedir(base, "/living-core.js") as r:
            self.assertIn("SpeechRecognition", r.read().decode("utf-8"))
        with self.pedir(base, "/api/celular/parear", {"codigo": estado["codigo"]}) as r:
            token = json.loads(r.read().decode("utf-8"))["token"]
        with self.pedir(base, "/api/living-core/estado", token=token) as r:
            dados = json.loads(r.read().decode("utf-8"))
            self.assertEqual(dados["tarefas"]["tarefas"][0]["estado"], "running")
        with self.pedir(base, "/api/living-core/mensagem", {"texto": "Olá"}, token) as r:
            self.assertTrue(json.loads(r.read().decode("utf-8"))["ok"])
        limite = time.time() + 2
        while time.time() < limite:
            with self.pedir(base, "/api/living-core/estado", token=token) as r:
                dados = json.loads(r.read().decode("utf-8"))
            if any(x.get("role") == "assistant" for x in dados["mensagens"]):
                break
            time.sleep(.03)
        respostas = [x["texto"] for x in dados["mensagens"] if x.get("role") == "assistant"]
        self.assertEqual(respostas[-1], "Resposta de teste: Olá")

    @unittest.skipUnless(celular.TEM_CRIPTO, "cryptography não instalada")
    def test_https_local_entrega_pagina(self):
        p = self.ponte(https=True)
        estado = p.iniciar(host="127.0.0.1", porta=0, https=True)
        self.assertTrue(estado["https"])
        self.assertTrue((self.pasta / "celular" / f"chave-{estado['ip']}.pem").is_file())
        ctx = ssl._create_unverified_context()
        base = f"https://127.0.0.1:{estado['porta']}"
        with self.pedir(base, "/celular", contexto=ctx) as r:
            self.assertEqual(r.status, 200)
            self.assertIn("Segunda tela", r.read().decode("utf-8"))


if __name__ == "__main__":
    unittest.main()
