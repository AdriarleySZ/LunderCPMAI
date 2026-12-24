"""1.17.1 — regressões do 9Router que o 1.17.0 não cobria.

Os testes da 1.17.0 simulavam o formato antigo do OpenCode (provedor com `models`). A API v2
lista os modelos à parte (`/api/model`), o painel do 9Router recusa chave de API (`/api/combos` é
401 sempre) e a gravação na config global apagava a chave da pessoa. Aqui cada um desses casos é
reproduzido contra um servidor 9Router de mentira com o mesmo contrato do de verdade.
"""

import json
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import os as _os_9r
_os_9r.environ.setdefault("LUNDERCODE_DETECTAR_9ROUTER", "0")  # testes não dependem do que a máquina tem
from lundercode import roteador9, rh as rh_mod  # noqa: E402
from lundercode.config import Config  # noqa: E402
from lundercode.opencode import ClienteOpenCode  # noqa: E402


class Roteador9Falso:
    """Contrato real do 9Router: `/v1/models` público, chat exige Bearer, painel exige login."""

    def __init__(self, chave="sk-boa"):
        self.chave = chave
        self.pedidos = []
        dono = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):        # silencia o log do http.server
                pass

            def _responder(self, codigo, corpo=None):
                dados = json.dumps(corpo or {}).encode("utf-8")
                self.send_response(codigo)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(dados)))
                self.end_headers()
                self.wfile.write(dados)

            def do_GET(self):
                dono.pedidos.append(("GET", self.path))
                if self.path == "/v1/models":
                    return self._responder(200, {"data": [
                        {"id": "arsenal", "owned_by": "combo"},
                        {"id": "gpt-cru", "owned_by": "kilo"},
                    ]})
                return self._responder(401, {"error": "entre no painel"})

            def do_POST(self):
                dono.pedidos.append(("POST", self.path))
                if self.path != "/v1/chat/completions":
                    return self._responder(401, {"error": "entre no painel"})
                if self.headers.get("Authorization") != "Bearer " + dono.chave:
                    return self._responder(401, {"error": "chave inválida"})
                return self._responder(200, {"choices": [{"message": {"content": "ok"}}]})

        self.servidor = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.servidor.server_address[1]}/v1"
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()

    def fechar(self):
        self.servidor.shutdown()
        self.servidor.server_close()


def config_temporaria(pasta, **extra):
    cfg = Config(Path(pasta) / "config.json")
    dados = {"router9_ativo": "sim", "router9_combo": "arsenal",
             "opencode_config_global_arquivo": str(Path(pasta) / "opencode.json")}
    dados.update(extra)
    cfg.atualizar(dados)
    return cfg


class TestComboVemDaApiPublica(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.r9 = Roteador9Falso()
        self.addCleanup(self.r9.fechar)
        self.cfg = config_temporaria(self.tmp.name, router9_url=self.r9.url)

    def test_combo_sai_do_models_e_nunca_do_painel(self):
        self.assertEqual(roteador9.modelos_do_combo(self.cfg), ["arsenal"])
        self.assertNotIn(("GET", "/api/combos"), self.r9.pedidos)
        self.assertNotIn(("GET", "/api/models"), self.r9.pedidos)

    def test_models_publico_nao_aprova_um_chat_sem_chave(self):
        r = roteador9.testar(self.cfg)
        self.assertFalse(r["ok"])
        self.assertIn("chave", r["texto"].lower())

    def test_chat_com_chave_boa_passa(self):
        self.cfg.atualizar({"router9_chave": "sk-boa"})
        r = roteador9.testar(self.cfg)
        self.assertTrue(r["ok"], r["texto"])

    def test_chave_ruim_e_recusa_e_nao_vaza_na_mensagem(self):
        self.cfg.atualizar({"router9_chave": "sk-errada"})
        r = roteador9.testar(self.cfg)
        self.assertFalse(r["ok"])
        self.assertIn("recusou", r["texto"].lower())
        self.assertNotIn("sk-errada", r["texto"])

    def test_chave_vem_dos_ajustes_e_nao_de_config_global_de_outro_agente(self):
        Path(self.cfg.get("opencode_config_global_arquivo")).write_text(json.dumps(
            {"provider": {"9router": {"options": {"apiKey": "sk-boa", "baseURL": self.r9.url}}}}), encoding="utf-8")
        self.assertEqual(roteador9.chave_efetiva(self.cfg), "")       # o Core não lê config global de outro agente
        self.cfg.atualizar({"router9_chave": "sk-boa"})
        self.assertEqual(roteador9.chave_efetiva(self.cfg), "sk-boa")
        self.assertTrue(roteador9.testar(self.cfg)["ok"])


class TestInjecaoNaoDestrutiva(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.caminho = Path(self.tmp.name) / "opencode.json"

    def escrever_global(self, **extra):
        dados = {"model": "9router/arsenal", "tema": "escuro", "provider": {
            "9router": {"npm": "@ai-sdk/openai-compatible", "name": "9Router",
                        "options": {"baseURL": "http://127.0.0.1:20128/v1", "apiKey": "sk-global"},
                        "models": {"arsenal": {"name": "arsenal", "modalities": {"input": ["text", "image"]}}}},
            "outro": {"options": {"apiKey": "sk-outro"}, "models": {"x": {"name": "x"}}}}}
        dados.update(extra)
        self.caminho.write_text(json.dumps(dados), encoding="utf-8")

    def test_config_inline_preserva_chave_e_modalidades(self):
        self.escrever_global()
        cfg = config_temporaria(self.tmp.name, router9_url="http://127.0.0.1:20128/v1")
        prov = roteador9.config_opencode(cfg, ["arsenal"])["provider"]["9router"]
        self.assertEqual(prov["options"]["apiKey"], "sk-global")
        self.assertEqual(prov["models"]["arsenal"]["modalities"], {"input": ["text", "image"]})

    def test_endereco_proprio_dos_ajustes_vence_o_global(self):
        self.escrever_global()
        cfg = config_temporaria(self.tmp.name, router9_url="http://10.0.0.2:20128/v1")
        prov = roteador9.config_opencode(cfg, ["arsenal"])["provider"]["9router"]
        self.assertEqual(prov["options"]["baseURL"], "http://10.0.0.2:20128/v1")
        self.assertEqual(prov["options"]["apiKey"], "sk-global")      # a chave continua

    def test_gravar_no_global_nao_apaga_chave_modelos_nem_outros_provedores(self):
        self.escrever_global()
        cfg = config_temporaria(self.tmp.name, router9_url="http://127.0.0.1:20128/v1")
        r = roteador9.gravar_no_global(cfg, ["arsenal"])
        self.assertTrue(r["ok"], r["erro"])
        salvo = json.loads(self.caminho.read_text(encoding="utf-8"))
        prov = salvo["provider"]["9router"]
        self.assertEqual(prov["options"]["apiKey"], "sk-global")       # antes era apagado
        self.assertEqual(prov["models"]["arsenal"]["modalities"], {"input": ["text", "image"]})
        self.assertEqual(salvo["provider"]["outro"]["options"]["apiKey"], "sk-outro")
        self.assertEqual(salvo["tema"], "escuro")
        self.assertEqual(salvo["model"], "9router/arsenal")

    def test_gravar_no_global_cria_do_zero_com_a_chave_dos_ajustes(self):
        cfg = config_temporaria(self.tmp.name, router9_chave="sk-ajustes")
        r = roteador9.gravar_no_global(cfg)
        self.assertTrue(r["ok"], r["erro"])
        prov = json.loads(self.caminho.read_text(encoding="utf-8"))["provider"]["9router"]
        self.assertEqual(prov["options"]["apiKey"], "sk-ajustes")
        self.assertIn("arsenal", prov["models"])


RESPOSTAS_V2 = {
    "/api/provider": {"data": [{"id": "opencode", "name": "OpenCode"}, {"id": "9router", "name": "9Router"}]},
    "/api/agent": {"data": [{"name": "build"}]},
    "/api/model": {"data": [
        {"id": "deepseek", "modelID": "deepseek", "providerID": "opencode", "name": "DeepSeek",
         "capabilities": {"tools": True}, "limit": {"context": 1000}},
        {"id": "arsenal", "modelID": "arsenal", "providerID": "9router", "name": "arsenal"},
    ]},
}


class ClienteV2:
    """ClienteOpenCode real com o transporte HTTP trocado por respostas fixas da v2."""

    def __init__(self, cfg):
        self.cli = ClienteOpenCode(cfg)
        self.cli._v2 = True
        self.cli.url_ativa = "http://127.0.0.1:9"

    def __enter__(self):
        self._patches = [
            mock.patch.object(self.cli, "_pedir",
                              side_effect=lambda metodo, caminho, *a, **k: RESPOSTAS_V2[caminho]),
            mock.patch.object(self.cli, "saude", return_value={"ok": True, "versao": "2.1.3",
                                                               "url": self.cli.url_ativa, "erro": "", "api": "v2"}),
        ]
        for p in self._patches:
            p.start()
        return self.cli

    def __exit__(self, *exc):
        for p in self._patches:
            p.stop()


class TestOpenCodeV2(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.cfg = config_temporaria(self.tmp.name)

    def test_api_provider_sem_models_recebe_os_modelos_de_api_model(self):
        with ClienteV2(self.cfg) as cli:
            prov = cli.provedores()
        por_id = {p["id"]: p for p in prov["providers"]}
        self.assertEqual([m["id"] for m in por_id["opencode"]["models"]], ["deepseek"])
        self.assertEqual(por_id["opencode"]["models"][0]["capabilities"], {"tools": True})
        self.assertEqual([m["id"] for m in por_id["9router"]["models"]], ["arsenal"])
        self.assertCountEqual(prov["connected"], ["opencode", "9router"])

    def test_configurado_reconhece_o_provedor_injetado(self):
        with ClienteV2(self.cfg) as cli:
            with mock.patch.object(cli, "saude", return_value={"ok": True, "versao": "2.1.3", "url": "",
                                                               "erro": "", "api": "v2"}):
                d = cli.configurado()
        self.assertTrue(d["ok"])
        self.assertIn("9router", d["provedores"])


class TestCatalogoDaEmpresa(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)

    def test_rh_ve_os_modelos_do_opencode_e_so_os_combos_do_9router(self):
        cfg = config_temporaria(self.tmp.name)
        with ClienteV2(cfg) as cli:
            rh = rh_mod.RH(cfg, lambda: cli, Path(self.tmp.name) / "rh.json")
            with mock.patch("lundercode.roteador9.listar_modelos",
                            return_value={"ok": True, "modelos": ["arsenal", "gpt-cru"],
                                          "combos": ["arsenal"], "erro": ""}):
                r = rh.descobrir()
        ids = {e["id"] for e in rh.catalogo()}
        self.assertTrue(r["ok"], r)
        self.assertEqual(ids, {"opencode/deepseek", "9router/arsenal"})
        esc = rh.escolher("ceo")
        self.assertTrue(esc["modelo"])
        self.assertFalse(esc.get("indisponivel"))

    def test_modelo_9router_vindo_do_opencode_nao_e_ignorado(self):
        cfg = config_temporaria(self.tmp.name, router9_ativo="nao")      # sem consulta direta ao 9Router
        cliente = type("C", (), {
            "saude": lambda s, timeout=4.0: {"ok": True, "versao": "2", "url": "", "erro": "", "api": "v2"},
            "provedores": lambda s: {"connected": ["9router"],
                                     "providers": [{"id": "9router", "models": {"arsenal": {"name": "arsenal"}}}]},
        })()
        rh = rh_mod.RH(cfg, lambda: cliente, Path(self.tmp.name) / "rh.json")
        with mock.patch("lundercode.roteador9.listar_modelos", side_effect=AssertionError("não devia consultar")):
            r = rh.descobrir()
        self.assertTrue(r["ok"], r)
        self.assertEqual({e["id"] for e in rh.catalogo()}, {"9router/arsenal"})


class TestConfigNaoPerdeChaves(unittest.TestCase):
    def test_chave_desconhecida_sobrevive_a_abrir_salvar(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        arquivo = Path(tmp.name) / "config.json"
        arquivo.write_text(json.dumps({"router9_chave": "sk-guardada", "chave_do_futuro": 42}), encoding="utf-8")
        cfg = Config(arquivo)
        self.assertEqual(cfg.get("chave_do_futuro"), 42)
        cfg.atualizar({"nome": "Adriarley"})
        salvo = json.loads(arquivo.read_text(encoding="utf-8"))
        self.assertEqual(salvo["chave_do_futuro"], 42)          # uma versão antiga não apaga mais
        self.assertEqual(salvo["router9_chave"], "sk-guardada")
        self.assertEqual(salvo["nome"], "Adriarley")
        self.assertNotIn("chave_do_futuro", cfg.publico())      # e não vai para o navegador


class TestRotaModelos(unittest.TestCase):
    """A interface precisa listar o combo de verdade, não um modelo fixo no HTML."""

    @classmethod
    def setUpClass(cls):
        from lundercode.servidor import Aplicativo, criar_servidor
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        raiz = Path(cls.tmp.name)
        web = raiz / "web"
        web.mkdir()
        (web / "index.html").write_text("<html>__TOKEN__</html>", encoding="utf-8")
        cfg = Config(raiz / "config.json")
        cfg.atualizar({"opencode_modelo": "9router/arsenal", "router9_ativo": "sim"})
        cls.app = Aplicativo(web, cfg)
        cls.app.orquestrador.cliente = type("C", (), {
            "saude": lambda s, timeout=4.0: {"ok": True, "versao": "2", "url": "", "erro": "", "api": "v2"},
            "modelos": lambda s: [{"id": "deepseek", "modelID": "deepseek", "providerID": "opencode",
                                   "name": "DeepSeek"}],
        })()
        cls.servidor = criar_servidor(cls.app, 0)
        threading.Thread(target=cls.servidor.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.servidor.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.app.terminais.fechar_todas()
        cls.servidor.shutdown()
        cls.servidor.server_close()
        cls.tmp.cleanup()

    def pedir(self, caminho):
        import urllib.request
        req = urllib.request.Request(self.base + caminho,
                                     headers={"X-LunderCode-Token": self.app.token})
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, json.load(r)

    def test_lista_traz_o_opencode_e_o_combo_do_9router(self):
        with mock.patch("lundercode.roteador9.em_uso", return_value=True), \
             mock.patch("lundercode.roteador9.modelos_do_combo", return_value=["arsenal"]):
            cod, d = self.pedir("/api/modelos")
        self.assertEqual(cod, 200)
        ids = [m["id"] for m in d["modelos"]]
        self.assertIn("opencode/deepseek", ids)
        self.assertIn("9router/arsenal", ids)
        self.assertEqual(d["padrao"], "9router/arsenal")


if __name__ == "__main__":
    unittest.main()
