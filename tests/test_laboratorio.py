"""Testes do Laboratório: política de execução, cliente do OpenCode, orquestração, pré-visualização,
checkpoints e rotas HTTP (incluindo os testes negativos de segurança).

Nada aqui depende de um OpenCode instalado: o cliente é exercitado contra um servidor HTTP falso que
implementa os mesmos endpoints documentados em https://opencode.ai/docs/server/.
"""

import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import os as _os_9r
_os_9r.environ.setdefault("LUNDERCODE_DETECTAR_9ROUTER", "0")  # testes não dependem do que a máquina tem
from lundercode import laboratorio as lab_mod, orquestrador as orq_mod, preview as pv_mod, seguranca
from lundercode.config import Config
from lundercode.opencode import ClienteOpenCode, ErroOpenCode, texto_das_partes
from lundercode.servidor import Aplicativo, criar_servidor


class ConfigTemporaria:
    def __init__(self, pasta: Path, **extra):
        self.cfg = Config(pasta / "config.json")
        dados = {"lab_pasta": str(pasta), "lab_timeout_s": 10, "preview_atualizar_s": 1, "lab_checkpoints": 5}
        dados.update(extra)
        self.cfg.atualizar(dados)

    def __getitem__(self, k):
        return self.cfg[k]

    def get(self, k, padrao=None):
        return self.cfg.get(k, padrao)

    def atualizar(self, d):
        return self.cfg.atualizar(d)


# ---------------------------------------------------------------------------
# Política de caminhos, comandos e segredos
# ---------------------------------------------------------------------------

class TestPolitica(unittest.TestCase):
    def test_dentro_de_bloqueia_escapar(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d) / "projeto"
            (base / "sub").mkdir(parents=True)
            fora = Path(d) / "segredo.txt"
            fora.write_text("x", encoding="utf-8")
            self.assertIsNotNone(seguranca.dentro_de(base, "sub/arq.txt"))
            self.assertIsNone(seguranca.dentro_de(base, "../segredo.txt"))
            self.assertIsNone(seguranca.dentro_de(base, fora))

    def test_comando_permitido(self):
        self.assertTrue(seguranca.comando_permitido("python", ["-m", "unittest"], "")[0])
        self.assertFalse(seguranca.comando_permitido("powershell", ["-Command", "x"], "")[0])
        self.assertFalse(seguranca.comando_permitido("curl", ["http://x"], "")[0])
        self.assertFalse(seguranca.comando_permitido("programa-inexistente", [], "")[0])
        self.assertTrue(seguranca.comando_permitido("eslint", ["."], "eslint")[0])
        self.assertFalse(seguranca.comando_permitido("python", ["a\nb"], "")[0])

    def test_executar_seguro_sucesso_timeout_e_bloqueio(self):
        with tempfile.TemporaryDirectory() as d:
            ok = seguranca.executar_seguro("python", ["-c", "print('oi')"], Path(d), timeout=20)
            self.assertTrue(ok["ok"])
            self.assertIn("oi", ok["saida"])
            lento = seguranca.executar_seguro("python", ["-c", "import time; time.sleep(5)"], Path(d), timeout=0.6)
            self.assertFalse(lento["ok"])
            self.assertEqual(lento["erro"], "tempo esgotado")
            proibido = seguranca.executar_seguro("cmd", ["/c", "echo x"], Path(d), timeout=5)
            self.assertFalse(proibido["ok"])
            self.assertIn("não é permitido", proibido["erro"])

    def test_redigir_segredos(self):
        texto = "chave=sk-abcdefghijklmnopqrstuvwx e token abcdef123456 e senha hunter2segredo"
        r = seguranca.redigir(texto, ["hunter2segredo"])
        self.assertNotIn("sk-abcdefghijklmnopqrstuvwx", r)
        self.assertNotIn("hunter2segredo", r)
        self.assertNotIn("abcdef123456", r)


# ---------------------------------------------------------------------------
# Cliente HTTP do OpenCode (servidor falso)
# ---------------------------------------------------------------------------

class OpenCodeFalso(BaseHTTPRequestHandler):
    chamadas = []
    sessoes = {}

    def log_message(self, *a):
        pass

    def _json(self, dados, codigo=200):
        b = json.dumps(dados).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        type(self).chamadas.append(("GET", self.path))
        if self.path == "/global/health":
            return self._json({"healthy": True, "version": "9.9.9-fake"})
        if self.path == "/config/providers":
            return self._json({"providers": [{"id": "fake"}], "connected": ["fake"]})
        if self.path == "/agent":
            return self._json([{"name": "build"}, {"name": "plan"}])
        if self.path.startswith("/session/") and self.path.endswith("/message?limit=40"):
            return self._json([{"info": {"id": "m1"}, "parts": [{"type": "text", "text": "resposta"}]}])
        self._json({}, 404)

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        corpo = json.loads(self.rfile.read(n) or b"{}")
        type(self).chamadas.append(("POST", self.path))
        if self.path == "/session":
            sid = f"ses_{len(type(self).sessoes) + 1}"
            type(self).sessoes[sid] = corpo
            return self._json({"id": sid, "title": corpo.get("title", "")})
        if self.path.endswith("/message"):
            return self._json({"info": {"id": "a1"}, "parts": [{"type": "text", "text": "feito: " + corpo["parts"][0]["text"][:20]}]})
        if self.path.endswith("/prompt_async"):
            return self._json({}, 204)
        if self.path.endswith("/abort"):
            return self._json(True)
        if "/permissions/" in self.path:
            return self._json(True)
        self._json({}, 404)


class TestClienteOpenCode(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), OpenCodeFalso)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.srv.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def setUp(self):
        OpenCodeFalso.chamadas.clear()
        OpenCodeFalso.sessoes.clear()
        with tempfile.TemporaryDirectory() as d:
            self.cfg = ConfigTemporaria(Path(d), opencode_url=self.url)
            self.cliente = ClienteOpenCode(self.cfg)

    def test_saude_e_configuracao(self):
        self.assertTrue(self.cliente.saude()["ok"])
        self.assertEqual(self.cliente.saude()["versao"], "9.9.9-fake")
        d = self.cliente.configurado()
        self.assertTrue(d["ok"])
        self.assertEqual(d["provedores"], ["fake"])
        self.assertIn("build", d["agentes"])

    def test_sessao_mensagem_abortar_e_permissao(self):
        s = self.cliente.criar_sessao("teste")
        self.assertTrue(s["id"].startswith("ses_"))
        r = self.cliente.enviar(s["id"], "olá mundo", esperar=True)
        self.assertIn("feito: olá mundo", r["resposta"])
        self.assertTrue(self.cliente.abortar(s["id"]))
        self.assertTrue(self.cliente.responder_permissao(s["id"], "p1", "uma"))
        self.assertTrue(self.cliente.responder_permissao(s["id"], "p2", "sempre"))
        self.assertTrue(self.cliente.responder_permissao(s["id"], "p3", "nao"))
        with self.assertRaises(ErroOpenCode):
            self.cliente.responder_permissao(s["id"], "p4", "talvez")

    def test_servidor_fora_do_ar_da_erro_com_instrucao(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = ConfigTemporaria(Path(d), opencode_url="http://127.0.0.1:9")
            c = ClienteOpenCode(cfg)
            s = c.saude(timeout=1)
            self.assertFalse(s["ok"])
            self.assertIn("opencode serve", s["erro"])

    def test_modelo_v2_usa_id_e_provider_id(self):
        self.cliente._v2 = True
        with patch.object(self.cliente, "_pedir") as pedir:
            self.cliente._configurar_sessao("ses_1", "build", "opencode/deepseek-v4.1-flash-free")
        pedidos = [c for c in pedir.call_args_list]
        self.assertTrue(any(c.args[:2] == ("POST", "/api/session/ses_1/model") for c in pedidos))
        corpo = next(c.args[2] for c in pedidos if c.args[:2] == ("POST", "/api/session/ses_1/model"))
        self.assertEqual(corpo, {"model": {"id": "deepseek-v4.1-flash-free", "providerID": "opencode"}})

    def test_texto_das_partes(self):
        self.assertEqual(texto_das_partes({"parts": [{"type": "text", "text": "a"}, {"type": "tool"}]}), "a")


class ClienteFalso:
    """Cliente em memória para exercitar a orquestração sem rede."""

    def __init__(self, atraso=0.05, falhar_em=None):
        self.atraso = atraso
        self.falhar_em = falhar_em or set()
        self.chamadas = []
        self.abortadas = []
        self.n = 0
        self.trava = threading.Lock()

    def saude(self, timeout=4.0):
        return {"ok": True, "versao": "x", "url": "mem", "erro": ""}

    def configurado(self):
        return {"ok": True, "erro": "", "versao": "x", "provedores": ["p"], "agentes": ["build"]}

    def garantir_escuta(self):
        pass

    def ouvir_eventos(self, ao_evento, parar):
        parar.wait(5)

    def criar_sessao(self, titulo, pai=None):
        with self.trava:
            self.n += 1
            return {"id": f"ses_{self.n}"}

    def enviar(self, sessao, texto, agente="", modelo="", esperar=True, timeout=600.0, sistema=""):
        self.chamadas.append((sessao, texto[:80]))
        time.sleep(self.atraso)
        if any(m in texto for m in self.falhar_em):
            raise ErroOpenCode("falha simulada do agente")
        return {"ok": True, "resposta": "resultado de " + sessao}

    def abortar(self, sessao):
        self.abortadas.append(sessao)
        return True

    def responder_permissao(self, sessao, permissao, resposta):
        return True


class TestOrquestrador(unittest.TestCase):
    def _cfg(self, d, **extra):
        base = {"lab_timeout_s": 10, "lab_max_agentes": 3}
        base.update(extra)
        return ConfigTemporaria(Path(d), **base)

    def test_fluxo_completo_e_papeis_concluidos(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = self._cfg(d)
            cliente = ClienteFalso()
            o = orq_mod.Orquestrador(cfg, None, cliente=cliente)
            r = o.iniciar("corrija o parser e adicione testes de regressão")
            self.assertEqual(r["modo"], "sequencial")
            self.assertEqual([p["id"] for p in r["papeis"]], ["implementacao", "testes", "integracao"])
            self.assertEqual(r["total"], 3)
            limite = time.time() + 15
            while time.time() < limite:
                t = o.obter(r["id"])
                if t["estado"] in ("concluido", "falhou", "cancelado"):
                    break
                time.sleep(0.05)
            t = o.obter(r["id"])
            self.assertEqual(t["estado"], "concluido")
            self.assertEqual(t["concluidos"], 3)
            self.assertEqual(len(cliente.chamadas), 3)
            self.assertTrue(o.eventos(r["id"]))

    def test_coordenador_nao_abre_tres_agentes_para_tarefa_simples(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = self._cfg(d)
            cliente = ClienteFalso()
            o = orq_mod.Orquestrador(cfg, None, cliente=cliente)
            r = o.iniciar("deixe a interface mais limpa")
            self.assertEqual(r["modo"], "individual")
            self.assertEqual([p["id"] for p in r["papeis"]], ["interface"])
            limite = time.time() + 10
            while time.time() < limite and o.obter(r["id"])["estado"] not in ("concluido", "falhou"):
                time.sleep(0.05)
            self.assertEqual(o.obter(r["id"])["estado"], "concluido")

    def test_modo_paralelo_respeita_escopos_separados(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = self._cfg(d)
            cliente = ClienteFalso(atraso=0.1)
            o = orq_mod.Orquestrador(cfg, None, cliente=cliente)
            r = o.iniciar("corrija o parser, ajuste a interface e adicione testes de regressão",
                          modo="paralelo")
            self.assertEqual(r["modo"], "paralelo")
            ids = [p["id"] for p in r["papeis"]]
            self.assertIn("implementacao", ids)
            self.assertIn("interface", ids)
            self.assertIn("testes", ids)
            limite = time.time() + 10
            while time.time() < limite and o.obter(r["id"])["estado"] not in ("concluido", "falhou"):
                time.sleep(0.05)
            self.assertEqual(o.obter(r["id"])["estado"], "concluido")

    def test_papel_com_falha_nao_trava_a_tarefa(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = self._cfg(d)
            cliente = ClienteFalso(falhar_em={"IMPLEMENTADOR"})
            o = orq_mod.Orquestrador(cfg, None, cliente=cliente)
            r = o.iniciar("implemente a coisa", papeis=["implementacao", "integracao"], modo="sequencial")
            limite = time.time() + 15
            while time.time() < limite:
                t = o.obter(r["id"])
                if t["estado"] in ("concluido", "falhou", "cancelado"):
                    break
                time.sleep(0.05)
            t = o.obter(r["id"])
            self.assertEqual(t["estado"], "concluido")     # a integração ainda fecha a tarefa
            implementacao = next(p for p in t["papeis"] if p["id"] == "implementacao")
            self.assertEqual(implementacao["estado"], "falhou")
            self.assertIn("falha simulada", implementacao["erro"])

    def test_cancelamento_aborta_sessoes(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = self._cfg(d)
            cliente = ClienteFalso(atraso=0.4)
            o = orq_mod.Orquestrador(cfg, None, cliente=cliente)
            r = o.iniciar("tarefa longa para cancelar")
            time.sleep(0.15)
            self.assertTrue(o.parar(r["id"]))
            time.sleep(0.3)
            t = o.obter(r["id"])
            self.assertEqual(t["estado"], "cancelado")
            self.assertTrue(cliente.abortadas)

    def test_permissao_do_agente_vai_para_a_interface_e_e_auditada(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = self._cfg(d)
            cliente = ClienteFalso(atraso=0.5)
            o = orq_mod.Orquestrador(cfg, None, cliente=cliente)
            r = o.iniciar("tarefa com pedido de permissão")
            t = o.tarefas[r["id"]]
            limite = time.time() + 5
            while not t.sessoes and time.time() < limite:
                time.sleep(0.02)
            sessao = next(iter(t.sessoes))
            o._tratar_evento({"tipo": "permission.updated",
                              "dados": {"id": "perm1", "sessionID": sessao, "type": "bash",
                                        "title": "rodar npm install", "metadata": {"command": "npm install"}}})
            pend = o.obter(r["id"])["permissoes"]
            self.assertEqual(len(pend), 1)
            self.assertEqual(pend[0]["titulo"], "rodar npm install")
            resp = o.responder_permissao(r["id"], "perm1", "nao")
            self.assertTrue(resp["ok"])
            self.assertEqual(o.obter(r["id"])["permissoes"], [])

    def test_sem_opencode_recusa_sem_fingir(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = self._cfg(d)
            cliente = ClienteFalso()
            cliente.saude = lambda timeout=4.0: {"ok": False, "erro": "fora do ar"}
            o = orq_mod.Orquestrador(cfg, None, cliente=cliente)
            with self.assertRaises(ErroOpenCode):
                o.iniciar("qualquer tarefa válida")


# ---------------------------------------------------------------------------
# Pré-visualização
# ---------------------------------------------------------------------------

class TestPreview(unittest.TestCase):
    def test_deteccao_estatica_e_node(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / "index.html").write_text("<h1>oi</h1>", encoding="utf-8")
            d1 = pv_mod.detectar(p)
            self.assertEqual(d1["tipo"], "estatico")
            (p / "package.json").write_text(json.dumps({"scripts": {"dev": "vite"}}), encoding="utf-8")
            d2 = pv_mod.detectar(p)
            self.assertEqual(d2["tipo"], "node")
            self.assertIn("dev", d2["args"])
            sem = pv_mod.detectar(Path(d) / "naoexiste")
            self.assertEqual(sem["tipo"], "desconhecido")

    def test_sobe_e_derruba_servidor_estatico_de_verdade(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "site"
            p.mkdir()
            (p / "index.html").write_text("<h1>lundercode viva</h1>", encoding="utf-8")
            cfg = ConfigTemporaria(Path(d))
            g = pv_mod.GerenciadorPreview(cfg)
            r = g.iniciar(p)
            try:
                self.assertTrue(r["ok"], r)
                url = r["url"]
                corpo = b""
                limite = time.time() + 6
                while time.time() < limite:
                    try:
                        with urllib.request.urlopen(url, timeout=3) as resp:
                            corpo = resp.read()
                        break
                    except (urllib.error.URLError, ConnectionError):
                        time.sleep(0.2)
                self.assertIn(b"lundercode viva", corpo)
                self.assertEqual(g.estado()["estado"], "rodando")
            finally:
                g.parar()
            self.assertEqual(g.estado()["estado"], "parado")
            with self.assertRaises((urllib.error.URLError, ConnectionError)):
                urllib.request.urlopen(url, timeout=2).read()

    def test_comando_perigoso_e_recusado(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = ConfigTemporaria(Path(d))
            g = pv_mod.GerenciadorPreview(cfg)
            r = g.iniciar(Path(d), comando="powershell -Command whoami")
            self.assertFalse(r["ok"])
            self.assertIn("não é permitido", r["erro"])


# ---------------------------------------------------------------------------
# Checkpoints, diffs e testes
# ---------------------------------------------------------------------------

class TestLaboratorioArquivos(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.pasta = Path(self.tmp.name) / "proj"
        self.pasta.mkdir()
        (self.pasta / "a.txt").write_text("versao 1", encoding="utf-8")
        (self.pasta / "tests").mkdir()
        (self.pasta / "tests" / "test_ok.py").write_text(
            "import unittest\nclass T(unittest.TestCase):\n    def test_ok(self):\n        self.assertTrue(True)\n",
            encoding="utf-8")
        self.cfg = ConfigTemporaria(Path(self.tmp.name))
        self.cfg.atualizar({"lab_pasta": str(self.pasta)})
        self.lab = lab_mod.Laboratorio(self.cfg)

    def tearDown(self):
        self.tmp.cleanup()

    def test_checkpoint_diff_e_restauracao_com_confirmacao(self):
        cp = self.lab.criar_checkpoint("inicial")
        self.assertTrue(cp["ok"], cp)
        (self.pasta / "a.txt").write_text("versao 2", encoding="utf-8")
        (self.pasta / "novo.txt").write_text("novo", encoding="utf-8")
        r = self.lab.diff("a.txt")
        self.assertTrue(r["ok"])
        self.assertIn("-versao 1", r["diff"])
        self.assertIn("+versao 2", r["diff"])
        alt = self.lab.alteracoes()
        self.assertEqual(alt["fonte"], "checkpoint")
        self.assertTrue(any(x["caminho"] == "novo.txt" and x["estado"] == "novo" for x in alt["lista"]))
        sem = self.lab.restaurar_checkpoint(cp["id"])
        self.assertTrue(sem.get("requer_confirmacao"))
        self.assertEqual((self.pasta / "a.txt").read_text("utf-8"), "versao 2")   # não mexeu
        ok = self.lab.restaurar_checkpoint(cp["id"], confirmado=True)
        self.assertTrue(ok["ok"], ok)
        self.assertEqual((self.pasta / "a.txt").read_text("utf-8"), "versao 1")

    def test_diff_recusa_fora_do_workspace(self):
        r = self.lab.diff("../config.json")
        self.assertFalse(r["ok"])
        self.assertIn("fora do workspace", r["erro"])

    def test_executa_testes_e_le_numeros(self):
        r = self.lab.executar_testes()
        self.assertTrue(r["executado"])
        self.assertEqual(r["total"], 1)
        self.assertEqual(r["aprovados"], 1)
        self.assertEqual(r["falhas"], 0)
        self.assertTrue(r["ok"])

    def test_teste_falhando_nao_e_mascarado(self):
        (self.pasta / "tests" / "test_ruim.py").write_text(
            "import unittest\nclass T(unittest.TestCase):\n    def test_ruim(self):\n        self.assertEqual(1, 2)\n",
            encoding="utf-8")
        r = self.lab.executar_testes()
        self.assertFalse(r["ok"])
        self.assertGreaterEqual(r["falhas"], 1)


# ---------------------------------------------------------------------------
# Rotas HTTP e testes negativos de segurança
# ---------------------------------------------------------------------------

class TestRotasLaboratorio(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        raiz = Path(cls.tmp.name)
        web = raiz / "web"
        web.mkdir()
        (web / "index.html").write_text("__TOKEN__", encoding="utf-8")
        cls.pasta = raiz / "workspace"
        cls.pasta.mkdir()
        (cls.pasta / "README.md").write_text("oi", encoding="utf-8")
        cls.cfg = Config(raiz / "config.json")
        cls.cfg.atualizar({"lab_pasta": str(cls.pasta), "lab_comando_testes": "", "opencode_url": "http://127.0.0.1:9"})
        cls.app = Aplicativo(web, cls.cfg)
        cls.srv = criar_servidor(cls.app, 0)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.app.laboratorio.fechar()
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.tmp.cleanup()

    def pedir(self, caminho, dados=None, token=True):
        h = {"Content-Type": "application/json"}
        if token:
            h["X-LunderCode-Token"] = self.app.token
        req = urllib.request.Request(self.base + caminho, headers=h,
                                     data=json.dumps(dados).encode() if dados is not None else None)
        return urllib.request.urlopen(req, timeout=20)

    def test_estado_sem_token_e_sem_csrf(self):
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.pedir("/api/lab/estado", token=False)
        self.assertEqual(ctx.exception.code, 401)
        req = urllib.request.Request(self.base + "/api/lab/estado", headers={
            "X-LunderCode-Token": self.app.token, "Origin": "http://evil.example"})
        with self.assertRaises(urllib.error.HTTPError) as ctx2:
            urllib.request.urlopen(req, timeout=10)
        self.assertEqual(ctx2.exception.code, 401)

    def test_estado_traz_dados_reais(self):
        r = json.load(self.pedir("/api/lab/estado"))
        self.assertEqual(r["workspace"], str(self.pasta.resolve()))
        self.assertIn("core", r)
        self.assertFalse(r["core"]["ok"])       # o 9Router não está configurado nesta porta
        self.assertIn("arquivos", r)

    def test_iniciar_usa_core_nativo_sem_exigir_opencode(self):
        resposta = json.load(self.pedir("/api/lab/iniciar", {"objetivo": "tarefa qualquer válida"}))
        self.assertTrue(resposta.get("id"))
        self.assertIn(resposta.get("state"), ("queued", "running", "error"))

    def test_pasta_fora_do_workspace_e_recusada(self):
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.pedir("/api/lab/iniciar", {"objetivo": "tarefa válida", "pasta": str(Path(self.tmp.name))})
        self.assertEqual(ctx.exception.code, 403)

    def test_diff_fora_do_workspace_e_recusado(self):
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.pedir("/api/lab/diff", {"caminho": "../web/index.html"})
        self.assertEqual(ctx.exception.code, 400)

    def test_restaurar_exige_confirmacao(self):
        cp = json.loads(self.pedir("/api/lab/checkpoint", {"mensagem": "teste"}).read())
        self.assertTrue(cp["ok"])
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.pedir("/api/lab/restaurar", {"id": cp["id"]})
        self.assertEqual(ctx.exception.code, 428)

    def test_corpo_malformado_nao_derruba(self):
        req = urllib.request.Request(self.base + "/api/lab/checkpoint", data=b"{nao json",
                                     headers={"X-LunderCode-Token": self.app.token, "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=10) as r:
            self.assertEqual(r.status, 200)     # corpo inválido vira {} e o checkpoint é criado

    def test_comando_de_testes_fora_da_lista_e_recusado(self):
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.pedir("/api/lab/testes", {"comando": "powershell -Command whoami"})
        self.assertIn(ctx.exception.code, (400, 403))


class TestChatHttpComClienteFalso(unittest.TestCase):
    """A rota HTTP do chat precisa usar o estado do Aplicativo, não o do Handler.

    Esse teste existe porque `_chat_opencode` já referenciou `self._chat_sessoes` e quebrava só
    quando exercitado pela rota real. O cliente falso evita rede e OpenCode instalado.
    """

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        raiz = Path(cls.tmp.name)
        web = raiz / "web"
        web.mkdir()
        (web / "index.html").write_text("__TOKEN__", encoding="utf-8")
        pasta = raiz / "workspace"
        pasta.mkdir()
        cfg = Config(raiz / "config.json")
        cfg.atualizar({"pasta_trabalho": str(pasta), "lab_pasta": str(pasta),
                       "opencode_url": "http://127.0.0.1:9", "lab_timeout_s": 10})
        cls.app = Aplicativo(web, cfg)
        cls.fake = ClienteFalso(atraso=0.01)
        cls.app.orquestrador.cliente = cls.fake
        cls.srv = criar_servidor(cls.app, 0)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.app.laboratorio.fechar()
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.tmp.cleanup()

    def pedir(self, caminho, corpo):
        req = urllib.request.Request(
            self.base + caminho, data=json.dumps(corpo).encode(),
            headers={"Content-Type": "application/json", "X-LunderCode-Token": self.app.token},
            method="POST")
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, r.read().decode("utf-8", "replace")

    def test_chat_usa_opencode_e_reaproveita_a_sessao(self):
        corpo = {"mensagens": [{"role": "user", "content": "oi"}],
                 "motor": "opencode", "conversa_id": "reuso"}
        st, texto = self.pedir("/api/chat", corpo)
        self.assertEqual(st, 200)
        self.assertIn("event: texto", texto)
        self.assertIn("resultado de ses_1", texto)
        self.assertEqual(self.fake.n, 1)
        self.pedir("/api/chat", corpo)
        self.assertEqual(self.fake.n, 1)      # mesma conversa, mesma sessão
        self.assertEqual(len(self.fake.chamadas), 2)

    def test_traducao_usa_o_cliente_do_aplicativo(self):
        st, texto = self.pedir("/api/traduzir", {"texto": "bom dia", "direcao": "pt-en"})
        self.assertEqual(st, 200)
        self.assertIn("resultado de ses_", texto)


if __name__ == "__main__":
    unittest.main()
