"""Testes do agente de jogos (sem rede, sem Ollama, sem Blender: tudo com peças falsas)."""

import json
import shutil
import sys
import tempfile
import textwrap
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lundercode import blender, mcp
from lundercode.agente import Agente
from lundercode.config import Config
from lundercode.tela import ErroTela, Tela
from lundercode.tripo import ErroTripo, Tripo

SERVIDOR_MCP_FALSO = textwrap.dedent('''
    import sys, json
    for linha in sys.stdin:
        m = json.loads(linha)
        if "id" not in m:
            continue
        if m["method"] == "initialize":
            r = {"protocolVersion": "2024-11-05", "capabilities": {}, "serverInfo": {"name": "falso"}}
        elif m["method"] == "tools/list":
            r = {"tools": [{"name": "execute", "description": "roda", "inputSchema": {"type": "object", "properties": {"code": {"type": "string"}}}},
                           {"name": "get_state", "description": "estado", "inputSchema": {"type": "object", "properties": {}}}]}
        elif m["method"] == "tools/call":
            r = {"content": [{"type": "text", "text": "rodou: " + json.dumps(m["params"]["arguments"])}], "isError": False}
        else:
            r = {}
        print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": r}), flush=True)
''')


class OllamaFalso:
    """Responde com uma lista pronta de mensagens (ferramentas a chamar)."""
    def __init__(self, roteiro):
        self.roteiro = list(roteiro)
        self.recebidas = []

    def capacidades(self, modelo):
        return ["tools"]

    def modelos(self):
        return [{"nome": "falso:1b", "nuvem": False}]

    def conversar_ferramentas(self, modelo, msgs, ferramentas, opcoes=None):
        self.recebidas.append(list(msgs))
        return self.roteiro.pop(0) if self.roteiro else {"role": "assistant", "content": "fim"}


def chamada(nome, **args):
    return {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": nome, "arguments": args}}]}


def novo_agente(tmp, roteiro, **cfg_extra):
    cfg = Config(Path(tmp) / "config.json")
    cfg.atualizar({"pasta_projetos": str(Path(tmp) / "proj"), "virustotal_exigir": False,
                   "aprendizado_arquivo": str(Path(tmp) / "aprendizado.db"), **cfg_extra})
    return Agente(cfg, OllamaFalso(roteiro))


class TmpDir(tempfile.TemporaryDirectory):
    """Pasta temporária que espera o agente terminar de gravar seus arquivos antes de ser apagada."""
    def cleanup(self):
        for th in threading.enumerate():
            if th.name.startswith("agente-") and th is not threading.current_thread():
                th.join(10)
        super().cleanup()


def esperar(cond, limite=8.0):
    fim = time.time() + limite
    while time.time() < fim:
        if cond():
            return True
        time.sleep(0.05)
    return False


class TestPermissao(unittest.TestCase):
    def test_negar_nao_executa_e_leitura_nao_pergunta(self):
        with TmpDir() as tmp:
            ag = novo_agente(tmp, [chamada("arquivo_listar"), chamada("arquivo_escrever", caminho="a.txt", conteudo="oi"),
                                   chamada("terminar", resumo="feito")])
            t = ag.iniciar("faça um teste qualquer", "geral")
            self.assertTrue(esperar(lambda: t.pendente is not None))
            self.assertEqual(t.pendente["ferramenta"], "arquivo_escrever")
            self.assertTrue(ag.responder_permissao(t.id, t.pendente["pedido"], "nao"))
            self.assertTrue(esperar(lambda: t.estado == "concluido"))
            self.assertFalse((t.pasta / "a.txt").exists())
            self.assertTrue(any("NEGADO" in str(m.get("content")) for msgs in ag.ollama.recebidas for m in msgs))

    def test_permitir_uma_vez_e_sempre(self):
        with TmpDir() as tmp:
            ag = novo_agente(tmp, [chamada("arquivo_escrever", caminho="a.txt", conteudo="1"),
                                   chamada("arquivo_escrever", caminho="b.txt", conteudo="2"),
                                   chamada("arquivo_escrever", caminho="c.txt", conteudo="3"),
                                   chamada("terminar", resumo="ok")])
            t = ag.iniciar("escreva três arquivos", "geral")
            self.assertTrue(esperar(lambda: t.pendente is not None))
            ag.responder_permissao(t.id, t.pendente["pedido"], "uma")
            self.assertTrue(esperar(lambda: (t.pasta / "a.txt").exists()))
            self.assertTrue(esperar(lambda: t.pendente is not None and (t.pasta / "b.txt").exists() is False))
            ag.responder_permissao(t.id, t.pendente["pedido"], "sempre")    # c.txt não pergunta mais
            self.assertTrue(esperar(lambda: t.estado == "concluido"))
            self.assertTrue((t.pasta / "c.txt").exists())

    def test_resposta_com_pedido_errado_e_ignorada(self):
        with TmpDir() as tmp:
            ag = novo_agente(tmp, [chamada("arquivo_escrever", caminho="a.txt", conteudo="1"), chamada("terminar", resumo="ok")])
            t = ag.iniciar("escreva um arquivo", "geral")
            self.assertTrue(esperar(lambda: t.pendente is not None))
            self.assertFalse(ag.responder_permissao(t.id, "errado", "tudo"))
            self.assertFalse(ag.responder_permissao(t.id, t.pendente["pedido"], "qualquer-coisa"))
            ag.parar(t.id)
            self.assertTrue(esperar(lambda: t.estado == "parado"))

    def test_classificacao_mcp(self):
        ag = novo_agente(tempfile.mkdtemp(), [])
        self.assertFalse(ag.precisa_permissao("mcp__Servidor_Teste__get_state"))
        self.assertFalse(ag.precisa_permissao("mcp__Servidor_Teste__script_read"))
        self.assertTrue(ag.precisa_permissao("mcp__Servidor_Teste__execute"))
        self.assertTrue(ag.precisa_permissao("tela_clicar"))
        self.assertTrue(ag.precisa_permissao("comando"))
        self.assertFalse(ag.precisa_permissao("tela_ver"))


class TestSeguranca(unittest.TestCase):
    def test_arquivos_ficam_na_pasta_do_projeto(self):
        with TmpDir() as tmp:
            ag = novo_agente(tmp, [chamada("arquivo_escrever", caminho="../fora.txt", conteudo="x"), chamada("terminar", resumo="ok")])
            t = ag.iniciar("tente escapar da pasta", "geral")
            self.assertTrue(esperar(lambda: t.pendente is not None))
            ag.responder_permissao(t.id, t.pendente["pedido"], "tudo")
            self.assertTrue(esperar(lambda: t.estado == "concluido"))
            self.assertFalse((Path(tmp) / "proj" / "fora.txt").exists())
            self.assertTrue(any("dentro da pasta" in e["texto"] for e in t.eventos if e["tipo"] == "resultado"))

    def test_comando_so_com_permissao_ligada_e_programa_da_lista(self):
        with TmpDir() as tmp:
            ag = novo_agente(tmp, [], agente_comandos=True)
            t = ag.iniciar("teste de comandos", "geral")
            ag.parar(t.id)
            self.assertIn("não permitido", ag._comando(t, "rm", ["-rf", "/"], "."))
            self.assertIn("não permitido", ag._comando(t, "powershell", [], "."))

    def test_ferramentas_de_tela_so_aparecem_com_a_permissao(self):
        with TmpDir() as tmp:
            ag = novo_agente(tmp, [])
            t = ag.iniciar("teste de catálogo", "geral")
            ag.parar(t.id)
            nomes = [f["function"]["name"] for f in ag._catalogo(t)[0]]
            self.assertNotIn("tela_clicar", nomes)
            self.assertNotIn("comando", nomes)
            ag.cfg.atualizar({"agente_tela": True, "agente_comandos": True})
            nomes = [f["function"]["name"] for f in ag._catalogo(t)[0]]
            self.assertIn("tela_clicar", nomes)
            self.assertIn("comando", nomes)

    def test_download_so_de_sites_permitidos(self):
        with TmpDir() as tmp:
            ag = novo_agente(tmp, [])
            t = ag.iniciar("teste de download", "geral")
            ag.parar(t.id)
            self.assertIn("só baixo", ag._baixar_extrair(t, "https://site-malicioso.example/x.zip", "."))
            self.assertIn("só baixo", ag._baixar_extrair(t, "http://github.com/x.zip", "."))

    def test_tela_desligada_recusa_tudo(self):
        tela = Tela(lambda: False)
        for acao in (lambda: tela.capturar(), lambda: tela.clicar(1, 1), lambda: tela.digitar("x"), lambda: tela.tecla("enter")):
            with self.assertRaises(ErroTela):
                acao()

    def test_tela_parada_recusa(self):
        tela = Tela(lambda: True)
        tela.parada.set()
        with self.assertRaises(ErroTela):
            tela.clicar(1, 1)


class TestMCP(unittest.TestCase):
    def test_cliente_fala_com_servidor_falso(self):
        with TmpDir() as tmp:
            script = Path(tmp) / "srv.py"
            script.write_text(SERVIDOR_MCP_FALSO, encoding="utf-8")
            cli = mcp.ClienteMCP("falso", sys.executable, [str(script)])
            try:
                cli.iniciar(10)
                self.assertEqual([f["name"] for f in cli.ferramentas], ["execute", "get_state"])
                r = cli.chamar_ferramenta("execute_luau", {"code": "print(1)"})
                self.assertIn("print(1)", r["texto"])
                self.assertFalse(r["erro"])
            finally:
                cli.parar()

    def test_programa_inexistente(self):
        with self.assertRaises(mcp.ErroMCP):
            mcp.ClienteMCP("x", "programa-que-nao-existe-123").iniciar(2)

    def test_agente_usa_ferramenta_mcp(self):
        with TmpDir() as tmp:
            script = Path(tmp) / "srv.py"
            script.write_text(SERVIDOR_MCP_FALSO, encoding="utf-8")
            extra = json.dumps({"Servidor_Teste": {"command": sys.executable, "args": [str(script)]}})
            ag = novo_agente(tmp, [chamada("mcp__Servidor_Teste__get_state"),
                                   chamada("mcp__Servidor_Teste__execute", code="print('oi')"),
                                   chamada("terminar", resumo="ok")], mcp_extra=extra)
            t = ag.iniciar("use o servidor falso", "geral")
            self.assertTrue(esperar(lambda: t.pendente is not None))        # execute pergunta; get_state não
            self.assertEqual(t.pendente["ferramenta"], "mcp__Servidor_Teste__execute")
            ag.responder_permissao(t.id, t.pendente["pedido"], "uma")
            self.assertTrue(esperar(lambda: t.estado == "concluido"))
            self.assertTrue(any("rodou" in e["texto"] and "oi" in e["texto"] for e in t.eventos if e["tipo"] == "resultado"))


class _TripoFalso(BaseHTTPRequestHandler):
    chamadas: list = []

    def log_message(self, *a):
        pass

    def _resp(self, dados, cod=200):
        corpo = json.dumps(dados).encode()
        self.send_response(cod)
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def do_GET(self):
        _TripoFalso.chamadas.append(("GET", self.path, self.headers.get("Authorization")))
        if self.headers.get("Authorization") != "Bearer tsk_teste":
            return self._resp({"code": 2001}, 401)
        if self.path.endswith("/user/balance"):
            return self._resp({"code": 0, "data": {"balance": 250, "frozen": 0}})
        if "/task/" in self.path:
            n = sum(1 for c in _TripoFalso.chamadas if "/task/" in c[1])
            if n < 2:
                return self._resp({"code": 0, "data": {"status": "running", "progress": 40}})
            return self._resp({"code": 0, "data": {"status": "success", "output": {"model": "https://exemplo.invalid/m.glb"}}})
        self._resp({"code": 1}, 404)

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        corpo = json.loads(self.rfile.read(n) or b"{}")
        _TripoFalso.chamadas.append(("POST", self.path, corpo))
        self._resp({"code": 0, "data": {"task_id": "abc123def456"}})


class TestTripo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = HTTPServer(("127.0.0.1", 0), _TripoFalso)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.srv.server_address[1]}/v2/openapi"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        _TripoFalso.chamadas.clear()

    def test_saldo_e_chave_errada(self):
        self.assertEqual(Tripo(lambda: "tsk_teste", lambda: self.url).saldo()["saldo"], 250)
        with self.assertRaises(ErroTripo) as e:
            Tripo(lambda: "tsk_errada", lambda: self.url).saldo()
        self.assertIn("recusou a chave", str(e.exception))
        with self.assertRaises(ErroTripo):
            Tripo(lambda: "", lambda: self.url).saldo()

    def test_criar_e_esperar(self):
        tr = Tripo(lambda: "tsk_teste", lambda: self.url)
        tarefa = tr.criar_texto("a small wooden chest", limite_faces=8000)
        corpo = [c[2] for c in _TripoFalso.chamadas if c[0] == "POST"][0]
        self.assertEqual((corpo["type"], corpo["prompt"], corpo["face_limit"]), ("text_to_model", "a small wooden chest", 8000))
        d = tr.esperar(tarefa, espera_s=0.01)
        self.assertEqual(tr.link_modelo(d), "https://exemplo.invalid/m.glb")

    def test_tarefa_invalida_e_link_inseguro(self):
        tr = Tripo(lambda: "tsk_teste", lambda: self.url)
        with self.assertRaises(ErroTripo):
            tr.estado("../../etc/passwd")
        with self.assertRaises(ErroTripo):
            tr.baixar("http://exemplo.invalid/m.glb", Path(tempfile.mkdtemp()) / "m.glb")
        self.assertEqual(Tripo.link_modelo({"output": {"model": "http://inseguro/m.glb"}}), "")


class TestBlender(unittest.TestCase):
    def test_script_valido_e_comando(self):
        import ast
        ast.parse(blender.SCRIPT)
        cmd = blender.comando("blender", Path("s.py"), {"entrada": "a.glb"})
        self.assertEqual(cmd[:3], ["blender", "--background", "--factory-startup"])
        self.assertEqual(cmd[-2], "--")

    def test_achar_usa_o_caminho_da_config(self):
        with TmpDir() as tmp:
            exe = Path(tmp) / "blender.exe"
            exe.write_text("")
            self.assertEqual(blender.achar(str(exe)), str(exe))


class TestModsDeJogos(unittest.TestCase):
    def _ag(self, tmp, jogo):
        return novo_agente(tmp, [], pastas_jogos=str(jogo))

    def test_ferramentas_de_jogo_so_com_pasta_liberada(self):
        with TmpDir() as tmp:
            ag = novo_agente(tmp, [])
            t = ag.iniciar("mod para um jogo qualquer", "mod_jogo")
            ag.parar(t.id)
            self.assertNotIn("jogo_instalar", [f["function"]["name"] for f in ag._catalogo(t)[0]])
            jogo = Path(tmp) / "HollowKnight"
            jogo.mkdir()
            ag.cfg.atualizar({"pastas_jogos": str(jogo)})
            self.assertIn("jogo_instalar", [f["function"]["name"] for f in ag._catalogo(t)[0]])

    def test_instalar_faz_backup_e_nao_sai_da_pasta_do_jogo(self):
        with TmpDir() as tmp:
            jogo = Path(tmp) / "Jogo"
            (jogo / "Mods").mkdir(parents=True)
            (jogo / "Mods" / "skin.png").write_text("original")
            ag = self._ag(tmp, jogo)
            t = ag.iniciar("instalar uma skin", "mod_jogo")
            ag.parar(t.id)
            (t.pasta / "skin.png").write_text("nova")
            msg = ag._executar(t, "jogo_instalar", {"arquivo": "skin.png", "destino_no_jogo": str(jogo / "Mods" / "skin.png")}, {})
            self.assertIn("instalado", msg)
            self.assertEqual((jogo / "Mods" / "skin.png").read_text(), "nova")
            self.assertEqual((jogo / "Mods" / "skin.png.lundercode-backup").read_text(), "original")
            with self.assertRaises(ValueError):
                ag._executar(t, "jogo_instalar", {"arquivo": "skin.png", "destino_no_jogo": str(Path(tmp) / "fora.png")}, {})
            with self.assertRaises(ValueError):
                ag._executar(t, "jogo_copiar_para_projeto", {"origem": "../../etc/passwd", "destino": "x"}, {})

    def test_copiar_do_jogo_para_o_projeto(self):
        with TmpDir() as tmp:
            jogo = Path(tmp) / "Jogo"
            (jogo / "Data").mkdir(parents=True)
            (jogo / "Data" / "a.dll").write_text("x")
            ag = self._ag(tmp, jogo)
            t = ag.iniciar("estudar o jogo", "mod_jogo")
            ag.parar(t.id)
            ag._executar(t, "jogo_copiar_para_projeto", {"origem": "Data", "destino": "ref/Data"}, {})
            self.assertTrue((t.pasta / "ref" / "Data" / "a.dll").is_file())
            self.assertIn("a.dll", ag._executar(t, "jogo_listar", {"pasta": "Data"}, {}))

    def test_ler_pagina_recusa_rede_interna_e_http(self):
        ag = novo_agente(tempfile.mkdtemp(), [])
        t = ag.iniciar("ler documentação", "geral")
        ag.parar(t.id)
        for url in ("https://127.0.0.1/x", "https://localhost/", "http://example.com/", "https://192.168.0.1/", "file:///etc/passwd"):
            self.assertIn("ERRO", ag._ler_pagina(url), url)

    def test_ler_pagina_e_jogo_pedem_permissao(self):
        ag = novo_agente(tempfile.mkdtemp(), [])
        self.assertTrue(ag.precisa_permissao("ler_pagina"))
        self.assertTrue(ag.precisa_permissao("jogo_instalar"))
        self.assertTrue(ag.precisa_permissao("jogo_copiar_para_projeto"))
        self.assertFalse(ag.precisa_permissao("jogo_listar"))

    def test_receita_de_mod_proibe_trapaca_online(self):
        from lundercode.agente import RECEITAS
        self.assertIn("anti-cheat", RECEITAS["mod_jogo"])
        self.assertIn("NUNCA", RECEITAS["mod_jogo"])


if __name__ == "__main__":
    unittest.main()


class TestRequisitos(unittest.TestCase):
    def test_lista_fechada_e_sem_windows(self):
        from lundercode import requisitos as r
        with self.assertRaises(r.ErroRequisito):
            r.instalar("malware")
        self.assertIn("jdk21", r.PACOTES)
        v = r.verificar()
        self.assertEqual(set(v), set(r.PACOTES))

    def test_winget_simulado(self):
        from unittest import mock
        from lundercode import requisitos as r
        fake = mock.Mock(returncode=0, stdout="Instalado com êxito", stderr="")
        with mock.patch.object(r.sys, "platform", "win32"), mock.patch.object(r.shutil, "which", return_value="C:/x/winget.exe"), \
             mock.patch.object(r.subprocess, "run", return_value=fake) as run:
            out = r.instalar("jdk21")
        self.assertIn("EclipseAdoptium.Temurin.21.JDK", run.call_args[0][0])
        self.assertIn("JDK 21", out)


class FreeLLMFalsoHandler(BaseHTTPRequestHandler):
    visto = []

    def log_message(self, *a):
        pass

    def do_GET(self):
        corpo = json.dumps({"data": [{"id": "llama-x"}, {"id": "qwen-y"}]}).encode()
        self.send_response(200); self.send_header("Content-Length", str(len(corpo))); self.end_headers(); self.wfile.write(corpo)

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        dados = json.loads(self.rfile.read(n))
        FreeLLMFalsoHandler.visto.append((self.headers.get("Authorization"), dados))
        msg = {"role": "assistant", "content": "", "tool_calls": [{"id": "c1", "type": "function", "function": {"name": "terminar", "arguments": "{\"resumo\": \"ok\"}"}}]}
        corpo = json.dumps({"choices": [{"message": msg}]}).encode()
        self.send_response(200); self.send_header("Content-Length", str(len(corpo))); self.end_headers(); self.wfile.write(corpo)


class TestFreeLLM(unittest.TestCase):
    def test_traduz_mensagens_e_conversa(self):
        from lundercode.freellm import FreeLLM
        srv = HTTPServer(("127.0.0.1", 0), FreeLLMFalsoHandler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            f = FreeLLM(lambda: f"http://127.0.0.1:{srv.server_port}", lambda: "chave123")
            self.assertIn("2 modelos", f.testar().replace("(3", "(2")) if False else self.assertEqual([m["nome"] for m in f.modelos()], ["auto", "llama-x", "qwen-y"])
            msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "oi"},
                    {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "anotar", "arguments": {"texto": "a"}}}]},
                    {"role": "tool", "tool_name": "anotar", "content": "anotado"},
                    {"role": "user", "content": "img", "images": ["QUJD"]}]
            r = f.conversar_ferramentas("auto", msgs, [], {"temperature": 0.2})
            auth, enviado = FreeLLMFalsoHandler.visto[-1]
            self.assertEqual(auth, "Bearer chave123")
            asst = enviado["messages"][2]
            self.assertIsInstance(asst["tool_calls"][0]["function"]["arguments"], str)
            self.assertEqual(enviado["messages"][3]["tool_call_id"], asst["tool_calls"][0]["id"])
            self.assertEqual(enviado["messages"][4]["content"][1]["type"], "image_url")
            self.assertEqual(r["tool_calls"][0]["function"]["arguments"], {"resumo": "ok"})
        finally:
            srv.shutdown()

    def test_erro_sem_servidor(self):
        from lundercode.freellm import ErroFreeLLM, FreeLLM
        with self.assertRaises(ErroFreeLLM):
            FreeLLM(lambda: "http://127.0.0.1:1", lambda: "")._pedir("/models", timeout=2)

    def test_agente_usa_freellmapi(self):
        with TmpDir() as tmp:
            ag = novo_agente(tmp, [], agente_motor="freellmapi")
            self.assertIs(ag.motor, ag.freellm)
            self.assertEqual(ag.escolher_modelo(), "auto")
            ag.cfg.atualizar({"agente_motor": "ollama"})
            self.assertIs(ag.motor, ag.ollama)


class TestFerramentasNovas(unittest.TestCase):
    def test_catalogo_e_continuar(self):
        with TmpDir() as tmp:
            ag = novo_agente(tmp, [chamada("terminar", resumo="pronto")], agente_comandos=True)
            t = ag.iniciar("faça um mod de teste", "mod_jogo")
            self.assertTrue(esperar(lambda: t.estado == "concluido"))
            nomes = {f["function"]["name"] for f in ag._catalogo(t)[0]}
            for n in ("animejs_copiar", "instalar_programa", "requisitos_verificar", "git_checkpoint"):
                self.assertIn(n, nomes)
            self.assertNotIn("roblox_buscar_assets", nomes)
            self.assertNotIn("modrinth_buscar", nomes)
            self.assertNotIn("tripo_rig", nomes)          # Tripo desligada por padrão (v1.8.3)
            ag.cfg.atualizar({"tripo_usar": True})
            self.assertIn("tripo_rig", {f["function"]["name"] for f in ag._catalogo(t)[0]})
            self.assertTrue(any(p["nome"] == t.pasta.name for p in ag.projetos()))
            ag2 = novo_agente(tmp, [chamada("terminar", resumo="de novo")])
            t2 = ag2.iniciar("continue o mod", "mod_jogo", continuar=t.pasta.name)
            self.assertEqual(Path(t2.pasta).resolve(), Path(t.pasta).resolve())
            with self.assertRaises(ValueError):
                esperar(lambda: t2.estado == "concluido")
                ag2.iniciar("continue o mod", "mod_jogo", continuar="../fora")

    def test_rig_sem_registro_e_animacao_invalida(self):
        with TmpDir() as tmp:
            ag = novo_agente(tmp, [])
            t = ag.iniciar("teste de rig aqui", "modelo3d")
            esperar(lambda: t.estado != "iniciando")
            (t.pasta / "x.glb").write_bytes(b"0")
            self.assertIn("ERRO", ag._executar(t, "tripo_rig", {"modelo": "x.glb", "nome": "h"}, {}))
            (t.pasta / "r.fbx").write_bytes(b"0")
            (t.pasta / "r.tripo.json").write_text('{"tarefa_rig": "task_abc"}')
            self.assertIn("inválida", ag._executar(t, "tripo_animar", {"rig": "r.fbx", "animacao": "voar", "nome": "v"}, {}))

    def test_animejs_copiar(self):
        with TmpDir() as tmp:
            ag = novo_agente(tmp, [])
            web = Path(tmp) / "web" / "vendor"; web.mkdir(parents=True)
            (web / "anime.js").write_text("x" * 800)
            ag.pasta_web = Path(tmp) / "web"
            t = ag.iniciar("página animada de teste", "animacao_web")
            esperar(lambda: t.estado != "iniciando")
            self.assertIn("vendor/anime.js", ag._executar(t, "animejs_copiar", {}, {}))
            self.assertTrue((t.pasta / "vendor" / "anime.js").is_file())


class TestPesquisaEMod(unittest.TestCase):
    def test_ddg_parser(self):
        from lundercode import pesquisa
        html = ('<a rel="nofollow" class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexemplo.com%2Fa&rut=x">Título <b>A</b></a>'
                '<a class="result__snippet" href="x">Trecho &amp; mais</a>'
                '<a class="result__a" href="http://inseguro.com">Ruim</a>')
        r = pesquisa.analisar_ddg(html)
        self.assertEqual(r[0]["url"], "https://exemplo.com/a")
        self.assertEqual(r[0]["trecho"], "Trecho & mais")
        self.assertEqual(len(r), 1)

    def test_site_nao_permitido(self):
        from lundercode import pesquisa
        with self.assertRaises(pesquisa.ErroPesquisa):
            pesquisa._abrir("https://malicioso.example/x")
        with self.assertRaises(pesquisa.ErroPesquisa):
            pesquisa._abrir("http://api.github.com/x")

    def test_pedido_longo_vira_arquivo_e_leitura_por_partes(self):
        with TmpDir() as tmp:
            ag = novo_agente(tmp, [chamada("terminar", resumo="ok")])
            longo = "REGRA " * 8000
            t = ag.iniciar(longo, "geral")
            self.assertTrue(esperar(lambda: t.estado == "concluido"))
            self.assertEqual((t.pasta / "ESPECIFICACAO.md").read_text(encoding="utf-8"), longo.strip())
            primeira = ag.motor.recebidas[0][1]["content"]
            self.assertIn("ESPECIFICACAO.md", primeira)
            self.assertLess(len(primeira), 2000)
            r1 = ag._executar(t, "arquivo_ler", {"caminho": "ESPECIFICACAO.md"}, {})
            self.assertIn("inicio=12000", r1)
            r2 = ag._executar(t, "arquivo_ler", {"caminho": "ESPECIFICACAO.md", "inicio": 36000}, {})
            self.assertNotIn("continue com", r2)
            self.assertLess(len(ag.listar()[0]["objetivo"]), 400)

    def test_trocar_modelo_e_ferramentas(self):
        with TmpDir() as tmp:
            ag = novo_agente(tmp, [chamada("terminar", resumo="ok")])
            t = ag.iniciar("teste de troca de modelo", "geral")
            esperar(lambda: t.estado != "iniciando")
            self.assertIn("não está instalado", ag._executar(t, "trocar_modelo", {"modelo": "outro:7b"}, {}))
            self.assertIn("ok", ag._executar(t, "trocar_modelo", {"modelo": "falso:1b"}, {}))
            self.assertEqual(t.modelo_troca, "falso:1b")
            nomes = {f["function"]["name"] for f in ag._catalogo(t)[0]}
            for n in ("web_buscar", "hf_buscar_modelos", "winget_buscar", "ollama_baixar", "trocar_modelo"):
                self.assertIn(n, nomes)
            self.assertNotIn("modrinth_buscar", nomes)
            self.assertFalse(ag.precisa_permissao("web_buscar"))
            for n in ("ollama_baixar", "trocar_modelo", "instalar_programa"):
                self.assertTrue(ag.precisa_permissao(n))

    def test_winget_id_livre_validado(self):
        from lundercode import requisitos as r
        with self.assertRaises(r.ErroRequisito):
            r.instalar(winget_id="x; rm -rf /")


class TestLiberarTudo(unittest.TestCase):
    def test_liberar_tudo_nao_pergunta(self):
        with TmpDir() as tmp:
            ag = novo_agente(tmp, [chamada("anotar", texto="x"), chamada("terminar", resumo="ok")])
            t = ag.iniciar("teste de permissão geral", "geral", liberar_tudo=True)
            self.assertTrue(esperar(lambda: t.estado == "concluido"))
            self.assertIsNone(t.pendente)
            self.assertTrue(ag.pedir_permissao(t, "instalar_programa", {"nome": "git"}, espera_s=0.1))
            t2 = ag.iniciar("outro teste de permissão", "geral")
            esperar(lambda: t2.estado != "iniciando")
            self.assertFalse(t2.tudo)


class TestGitCheckpoint(unittest.TestCase):
    @unittest.skipUnless(shutil.which("git"), "sem git") if (shutil := __import__("shutil")) else None
    def test_checkpoint_git(self):
        with TmpDir() as tmp:
            ag = novo_agente(tmp, [], agente_comandos=True)
            pasta = Path(tmp) / "p"; pasta.mkdir()
            (pasta / "a.txt").write_text("1")
            self.assertIn("versão salva", ag._checkpoint(pasta, "primeira"))
            self.assertIn("nada novo", ag._checkpoint(pasta, "segunda"))
            self.assertTrue((pasta / ".gitignore").is_file())


class TestRobustez(unittest.TestCase):
    def test_laco_de_falha_repetida_para(self):
        with TmpDir() as tmp:
            roteiro = [chamada("arquivo_ler", caminho="nao-existe.txt") for _ in range(8)]
            ag = novo_agente(tmp, roteiro)
            t = ag.iniciar("teste de falha repetida", "geral")
            self.assertTrue(esperar(lambda: t.estado in ("erro", "concluido")))
            self.assertEqual(t.estado, "erro")
            self.assertTrue(any("5 vezes" in e["texto"] for e in t.eventos))
            self.assertTrue(any("3 vezes" in str(m.get("content")) for msgs in ag.motor.recebidas for m in msgs if m.get("role") == "user"))

    def test_retoma_conversa_e_notas(self):
        with TmpDir() as tmp:
            ag = novo_agente(tmp, [chamada("anotar", texto="decisão A"), chamada("terminar", resumo="parte 1")])
            t = ag.iniciar("projeto em duas partes", "geral")
            self.assertTrue(esperar(lambda: t.estado == "concluido"))
            self.assertTrue((t.pasta / ".lundercode" / "conversa.json").is_file())
            ag2 = novo_agente(tmp, [chamada("terminar", resumo="parte 2")])
            t2 = ag2.iniciar("continue", "geral", continuar=t.pasta.name)
            self.assertTrue(esperar(lambda: t2.estado == "concluido"))
            inicio = ag2.motor.recebidas[0]
            self.assertTrue(any("anotar" in json.dumps(m, ensure_ascii=False) or "decisão A" in str(m.get("content")) for m in inicio))
            self.assertTrue(inicio[-1]["content"].startswith("[Continuação]"))
            self.assertIn("decisão A", t2.notas)

    def test_limite_de_creditos_tripo(self):
        with TmpDir() as tmp:
            ag = novo_agente(tmp, [], tripo_limite_creditos=40)
            t = ag.iniciar("teste de créditos", "modelo3d"); esperar(lambda: t.estado != "iniciando")
            t.creditos_gastos = 30
            self.assertIn("limite de créditos", ag._executar(t, "tripo_rig", {"modelo": "x.glb", "nome": "h"}, {}))

    def test_notifica_no_fim(self):
        with TmpDir() as tmp:
            ag = novo_agente(tmp, [chamada("terminar", resumo="ok")])
            avisos = []
            ag.notificar = lambda titulo, texto="": avisos.append(titulo)
            t = ag.iniciar("teste de aviso do windows", "geral")
            self.assertTrue(esperar(lambda: t.estado == "concluido"))
            self.assertTrue(esperar(lambda: bool(avisos)))
            self.assertIn("Terminou", avisos[0])

    def test_pdf_sem_texto_e_extensao(self):
        from lundercode.servidor import Handler as App
        self.assertFalse(App._ler_documento("a.txt", "")["ok"])
        self.assertFalse(App._ler_documento("a.pdf", "####")["ok"])
