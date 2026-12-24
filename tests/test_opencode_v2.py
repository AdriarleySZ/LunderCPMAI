"""Testes do adaptador HTTP para o OpenCode 2 (endpoints `/api/...`).

O servidor falso devolve os formatos documentados em https://opencode.ai/v2/docs/api/ — sem
depender de uma instalação real e sem rede.
"""

import json
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lundercode.opencode import ClienteOpenCode


class OpenCodeV2Falso(BaseHTTPRequestHandler):
    chamadas = []

    def log_message(self, *a):
        pass

    def _json(self, dados, codigo=200):
        b = json.dumps(dados).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def _vazio(self, codigo=204):
        self.send_response(codigo)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        caminho = urlparse(self.path).path
        type(self).chamadas.append(("GET", caminho))
        if caminho == "/api/info":
            return self._json({"version": "2.1.3", "urls": ["http://127.0.0.1"]})
        if caminho == "/api/provider":
            return self._json({"data": [{"id": "opencode"}]})
        if caminho == "/api/agent":
            return self._json({"data": [{"id": "build", "name": "Build"}]})
        if caminho == "/api/session":
            return self._json({"data": [{"id": "ses_1"}]})
        if caminho == "/api/session/ses_1/message":
            return self._json({"data": [
                {"id": "m1", "type": "user", "text": "oi"},
                {"id": "m2", "type": "assistant", "content": [{"type": "text", "text": "OK"}]},
                {"id": "m3", "type": "idle", "outcome": "success"},
            ]})
        if caminho == "/api/session/ses_1/diff":
            return self._json({"data": [{"file": "a.txt", "patch": "+oi"}]})
        return self._json({"erro": "rota desconhecida"}, 404)

    def do_POST(self):
        caminho = urlparse(self.path).path
        type(self).chamadas.append(("POST", caminho))
        tamanho = int(self.headers.get("Content-Length") or 0)
        if tamanho:
            self.rfile.read(tamanho)
        if caminho == "/api/session":
            return self._json({"data": {"id": "ses_1"}})
        if caminho == "/api/session/ses_1/agent":
            return self._vazio()
        if caminho == "/api/session/ses_1/model":
            return self._vazio()
        if caminho == "/api/session/ses_1/prompt":
            return self._json({"data": {"id": "msg_1"}})
        if caminho == "/api/experimental/session/ses_1/wait":
            return self._vazio()
        if caminho == "/api/session/ses_1/interrupt":
            return self._json({"data": {"interrupted": True}})
        if caminho == "/api/session/ses_1/permission/p1/reply":
            return self._vazio()
        return self._json({"erro": "rota desconhecida"}, 404)


class ConfigFalsa(dict):
    def get(self, chave, padrao=None):
        return super().get(chave, padrao)


class TestClienteOpenCodeV2(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.servidor = ThreadingHTTPServer(("127.0.0.1", 0), OpenCodeV2Falso)
        cls.porta = cls.servidor.server_address[1]
        cls.thread = threading.Thread(target=cls.servidor.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.servidor.shutdown()
        cls.servidor.server_close()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        OpenCodeV2Falso.chamadas.clear()
        self.cfg = ConfigFalsa(opencode_url=f"http://127.0.0.1:{self.porta}", opencode_senha="",
                               opencode_usuario="opencode", opencode_modelo="opencode/teste")
        self.c = ClienteOpenCode(self.cfg)
        self.c.pasta_ativa = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_saude_configuracao_e_sessao(self):
        s = self.c.saude()
        self.assertTrue(s["ok"])
        self.assertEqual(s["api"], "v2")
        self.assertEqual(s["versao"], "2.1.3")
        c = self.c.configurado()
        self.assertTrue(c["ok"])
        self.assertEqual(c["api"], "v2")
        self.assertEqual(c["provedores"], ["opencode"])
        self.assertEqual(c["agentes"], ["Build"])

        sessao = self.c.criar_sessao("teste")
        self.assertEqual(sessao["id"], "ses_1")
        self.assertIn(("POST", "/api/session"), OpenCodeV2Falso.chamadas)

    def test_enviar_aguarda_e_devolve_texto(self):
        self.c.saude()
        r = self.c.enviar("ses_1", "responda OK", agente="build", modelo="opencode/teste",
                          timeout=10)
        self.assertTrue(r["ok"])
        self.assertEqual(r["resposta"], "OK")
        self.assertIn(("POST", "/api/session/ses_1/prompt"), OpenCodeV2Falso.chamadas)
        self.assertIn(("POST", "/api/experimental/session/ses_1/wait"), OpenCodeV2Falso.chamadas)

    def test_interrupt_permissao_e_diff(self):
        self.c.saude()
        self.assertTrue(self.c.abortar("ses_1"))
        self.assertTrue(self.c.responder_permissao("ses_1", "p1", "once"))
        self.assertEqual(self.c.diff("ses_1"), [{"file": "a.txt", "patch": "+oi"}])

    def test_normaliza_eventos_v2(self):
        tipo, props = ClienteOpenCode._normalizar_evento_v2({
            "type": "session.execution.succeeded", "data": {"sessionID": "ses_1"}})
        self.assertEqual(tipo, "session.idle")
        self.assertEqual(props["sessionID"], "ses_1")

        tipo, props = ClienteOpenCode._normalizar_evento_v2({
            "type": "session.tool.success",
            "data": {"sessionID": "ses_1", "name": "write", "input": {"path": "a.txt"}}})
        self.assertEqual(tipo, "message.part.updated")
        self.assertEqual(props["part"]["state"]["status"], "completed")

        tipo, props = ClienteOpenCode._normalizar_evento_v2({
            "type": "permission.asked",
            "data": {"sessionID": "ses_1", "id": "p1", "action": "shell", "resources": ["ls"]}})
        self.assertEqual(tipo, "permission.updated")
        self.assertEqual(props["id"], "p1")
        self.assertIn("shell", props["title"])


if __name__ == "__main__":
    unittest.main()
