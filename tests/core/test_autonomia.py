"""Autonomia do LunderCode Core com o 9Router: «Faça um HTML básico escrito Olá Mundo» cria e fecha o arquivo sozinho.

Cada caso roda contra um 9Router de mentira (servidor HTTP local, contrato OpenAI-compatible), sem rede externa:
- a chave de API do 9Router é opcional (o serviço só a exige com REQUIRE_API_KEY=true);
- o chat comum sobe para o Core quando o pedido é de arquivo, no PC e no celular (mesmo servidor);
- modelo que só cola o código no chat recebe um lembrete e, no limite, o bloco é salvo e isso é contado;
- streams com id/nome repetidos, sem índice ou com erro no meio não derrubam a ferramenta.
"""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from lundercode.config import Config  # noqa: E402
from lundercode.core import intencao  # noqa: E402
from lundercode.core.engine import CoreEngine  # noqa: E402
from lundercode.core.model_client import ModelError, RouterClient  # noqa: E402
from lundercode.core.persistence import SessionStore  # noqa: E402
from lundercode.core.session_client import CoreSessionClient  # noqa: E402
from lundercode.router9_processo import Gerenciador9Router  # noqa: E402
from lundercode.servidor import Aplicativo, criar_servidor  # noqa: E402

HTML = '<!DOCTYPE html>\n<html lang="pt-BR"><head><meta charset="utf-8"><title>Olá</title></head><body><h1>Olá Mundo</h1></body></html>\n'
PEDIDO = "Faça um HTML básico escrito Olá Mundo"


def chamada(nome="write_file", args=None, cid="call_1"):
    return {"id": cid, "type": "function", "function": {"name": nome, "arguments": json.dumps(args or {}, ensure_ascii=False)}}


def grava_html(cid="call_1"):
    return chamada("write_file", {"path": "index.html", "content": HTML}, cid)


class Roteador9Falso:
    """`/v1/models` público; `/v1/chat/completions` decidido por `comportamento(corpo, numero_do_pedido) -> mensagem`."""

    def __init__(self, comportamento, exigir_chave="", modo_stream="normal"):
        self.comportamento = comportamento
        self.exigir_chave = exigir_chave
        self.modo_stream = modo_stream
        self.pedidos = []
        dono = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _json(self, codigo, obj):
                b = json.dumps(obj).encode()
                self.send_response(codigo)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def do_GET(self):
                if self.path.endswith("/models"):
                    return self._json(200, {"data": [{"id": "arsenal", "owned_by": "combo"}]})
                self._json(404, {})

            def do_POST(self):
                corpo = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                dono.pedidos.append({"auth": self.headers.get("Authorization"), "corpo": corpo})
                if dono.exigir_chave and self.headers.get("Authorization") != "Bearer " + dono.exigir_chave:
                    return self._json(401, {"error": {"message": "Invalid API key"}})
                msg = dono.comportamento(corpo, len(dono.pedidos))
                if not corpo.get("stream"):
                    return self._json(200, {"choices": [{"index": 0, "message": msg, "finish_reason": "stop"}]})
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                dono._stream(self, msg)

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    @property
    def url(self):
        return f"http://127.0.0.1:{self.srv.server_address[1]}/v1"

    def fechar(self):
        self.srv.shutdown()
        self.srv.server_close()

    def _stream(self, h, msg):
        def ev(o):
            h.wfile.write(("data: " + json.dumps(o) + "\n\n").encode())
            h.wfile.flush()
        if self.modo_stream == "erro":
            ev({"error": {"message": "provider exploded sk-segredo-123"}})
            return
        if msg.get("content"):
            ev({"choices": [{"index": 0, "delta": {"content": msg["content"]}}]})
        for pos, tc in enumerate(msg.get("tool_calls") or []):
            f = tc["function"]
            a = f["arguments"]
            if self.modo_stream == "repete":          # id e nome reenviados em todo pedaço
                for parte in (a[:15], a[15:]):
                    ev({"choices": [{"delta": {"tool_calls": [{"index": 0, "id": tc["id"], "function": {"name": f["name"], "arguments": parte}}]}}]})
            elif self.modo_stream == "sem_indice":
                ev({"choices": [{"delta": {"tool_calls": [{"id": tc["id"], "function": {"name": f["name"], "arguments": ""}}]}}]})
                ev({"choices": [{"delta": {"tool_calls": [{"function": {"arguments": a}}]}}]})
            elif self.modo_stream == "mesmo_indice":  # chamadas paralelas diferentes, todas com index 0
                ev({"choices": [{"delta": {"tool_calls": [{"index": 0, "id": tc["id"], "function": {"name": f["name"], "arguments": a}}]}}]})
            else:
                ev({"choices": [{"delta": {"tool_calls": [{"index": pos, "id": tc["id"], "function": {"name": f["name"], "arguments": ""}}]}}]})
                ev({"choices": [{"delta": {"tool_calls": [{"index": pos, "function": {"arguments": a}}]}}]})
        ev({"choices": [{"delta": {}, "finish_reason": "stop"}]})
        h.wfile.write(b"data: [DONE]\n\n")
        h.wfile.flush()


def modelo_obediente(corpo, n):
    """Chama write_file na 1ª vez e confirma na 2ª."""
    if not any(m.get("role") == "tool" for m in corpo["messages"]):
        return {"role": "assistant", "content": "", "tool_calls": [grava_html()]}
    return {"role": "assistant", "content": "Criei o index.html com Olá Mundo."}


def modelo_preguicoso(corpo, n):
    """Cola o código no chat; só grava quando recebe o lembrete."""
    msgs = corpo["messages"]
    if any(m.get("role") == "tool" for m in msgs):
        return {"role": "assistant", "content": "Pronto: index.html criado."}
    if any(m.get("role") == "user" and "write_file" in str(m.get("content")) and "ainda não gravou" in str(m.get("content")) for m in msgs):
        return {"role": "assistant", "content": "", "tool_calls": [grava_html()]}
    return {"role": "assistant", "content": "Aqui está:\n```html\n" + HTML + "```"}


def modelo_teimoso(corpo, n):
    """Nunca usa ferramenta: sempre devolve o código em texto."""
    return {"role": "assistant", "content": "Segue o código:\n```html\n" + HTML + "```"}


def modelo_sem_codigo(corpo, n):
    return {"role": "assistant", "content": "Claro! Vou criar para você."}


def cfg_para(d, roteador, **extra):
    base = {"pasta_trabalho": d, "router9_url": roteador.url, "router9_combo": "arsenal", "router9_chave": "",
            "core_timeout": 10, "core_model_timeout": 10, "core_max_passos": 8}
    base.update(extra)
    return base


class IntencaoTests(unittest.TestCase):
    POSITIVOS = [PEDIDO, "faz um site de portfólio", "Crie um arquivo txt com a lista de compras",
                 "cria um script python que renomeia arquivos", "monte uma página de login", "corrija o index.html",
                 "altere style.css pra azul", "Escreva um programa em C que soma dois números",
                 "quero que você crie um jogo da velha em javascript", "gera um app de tarefas",
                 "create a basic HTML hello world", "Faça um bot de discord em python", "programe uma calculadora"]
    NEGATIVOS = ["Como faço um HTML?", "o que é HTML?", "Faça um resumo do arquivo anexo", "explique o que é uma API",
                 "não crie arquivo, só me mostre o código em python", "faça uma receita de bolo", "oi tudo bem",
                 "qual a capital da França", "Crie uma lista de compras", "como criar um site",
                 "só explique o que esse script faz", "traduza este texto para inglês", ""]

    def test_pedidos_de_arquivo(self):
        self.assertEqual([t for t in self.POSITIVOS if not intencao.pede_arquivo(t)], [])

    def test_perguntas_e_textos_nao_sao_pedido_de_arquivo(self):
        self.assertEqual([t for t in self.NEGATIVOS if intencao.pede_arquivo(t)], [])

    def test_bloco_usa_nome_do_comentario_dica_e_padrao_da_linguagem(self):
        r = ("**index.html**\n```html\n<h1>oi</h1>\n```\nrode:\n```bash\nopen index.html\n```\n"
             "```css\n/* arquivo: css/a.css */\nbody{}\n```\n```python\nprint(1)\n```")
        self.assertEqual(intencao.extrair_blocos(r, PEDIDO),
                         [("index.html", "<h1>oi</h1>\n"), ("css/a.css", "body{}\n"), ("main.py", "print(1)\n")])

    def test_bloco_ignora_shell_sem_nome_e_bloco_sem_linguagem(self):
        self.assertEqual(intencao.extrair_blocos("```bash\nls\n```\n```\nsolto\n```", ""), [])

    def test_bloco_com_nome_do_pedido(self):
        self.assertEqual(intencao.extrair_blocos("```python\nprint(1)\n```", "crie app.py"), [("app.py", "print(1)\n")])

    def test_bloco_recusa_caminho_que_escapa(self):
        self.assertEqual(intencao.extrair_blocos("```html\n<!-- arquivo: ../../etc/x.html -->\n<p>x</p>\n```", ""), [])
        self.assertEqual(intencao.extrair_blocos("```html\n<!-- arquivo: C:/x.html -->\n<p>x</p>\n```", ""), [])


class ClienteModeloTests(unittest.TestCase):
    def setUp(self):
        self.r9 = Roteador9Falso(modelo_obediente)
        self.addCleanup(self.r9.fechar)

    def cliente(self, **extra):
        return RouterClient({"router9_url": self.r9.url, "router9_combo": "arsenal", "router9_chave": "", **extra})

    TOOLS = [{"type": "function", "function": {"name": "write_file"}}]

    def test_sem_chave_a_requisicao_vai_sem_authorization(self):
        msg, _ = self.cliente().complete([{"role": "user", "content": "x"}], self.TOOLS)
        self.assertEqual(msg["tool_calls"][0]["function"]["name"], "write_file")
        self.assertIsNone(self.r9.pedidos[0]["auth"])

    def test_com_chave_envia_bearer(self):
        self.cliente(router9_chave="sk-teste").complete([{"role": "user", "content": "x"}], self.TOOLS)
        self.assertEqual(self.r9.pedidos[0]["auth"], "Bearer sk-teste")

    def test_401_sem_chave_explica_o_que_fazer(self):
        self.r9.exigir_chave = "sk-certa"
        with self.assertRaises(ModelError) as ctx:
            self.cliente().complete([{"role": "user", "content": "x"}], self.TOOLS)
        self.assertIn("REQUIRE_API_KEY", str(ctx.exception))
        self.assertIn("Ajustes", str(ctx.exception))

    def test_401_com_chave_errada_nao_vaza_a_chave(self):
        self.r9.exigir_chave = "sk-certa"
        with self.assertRaises(ModelError) as ctx:
            self.cliente(router9_chave="sk-errada-123").complete([{"role": "user", "content": "x"}], self.TOOLS)
        self.assertNotIn("sk-errada-123", str(ctx.exception))

    def stream(self, modo, comportamento=modelo_obediente):
        self.r9.comportamento = comportamento
        self.r9.modo_stream = modo
        return self.cliente().complete([{"role": "user", "content": "x"}], self.TOOLS, on_token=lambda t: None)[0]

    def test_stream_com_id_e_nome_repetidos_em_todo_pedaco(self):
        msg = self.stream("repete")
        self.assertEqual(len(msg["tool_calls"]), 1)
        self.assertEqual(msg["tool_calls"][0]["id"], "call_1")
        self.assertEqual(msg["tool_calls"][0]["function"]["name"], "write_file")
        self.assertEqual(json.loads(msg["tool_calls"][0]["function"]["arguments"])["path"], "index.html")

    def test_stream_sem_indice(self):
        msg = self.stream("sem_indice")
        self.assertEqual(msg["tool_calls"][0]["function"]["name"], "write_file")
        self.assertEqual(json.loads(msg["tool_calls"][0]["function"]["arguments"])["path"], "index.html")

    def test_stream_chamadas_paralelas_com_o_mesmo_indice(self):
        def duas(corpo, n):
            return {"role": "assistant", "content": "", "tool_calls": [
                chamada("write_file", {"path": "a.txt", "content": "A"}, "c_a"),
                chamada("write_file", {"path": "b.txt", "content": "B"}, "c_b")]}
        msg = self.stream("mesmo_indice", duas)
        self.assertEqual([c["id"] for c in msg["tool_calls"]], ["c_a", "c_b"])
        self.assertEqual([json.loads(c["function"]["arguments"])["path"] for c in msg["tool_calls"]], ["a.txt", "b.txt"])

    def test_stream_chamadas_paralelas_com_indices_normais(self):
        def duas(corpo, n):
            return {"role": "assistant", "content": "", "tool_calls": [
                chamada("write_file", {"path": "a.txt", "content": "A"}, "c_a"),
                chamada("write_file", {"path": "b.txt", "content": "B"}, "c_b")]}
        msg = self.stream("normal", duas)
        self.assertEqual([c["id"] for c in msg["tool_calls"]], ["c_a", "c_b"])

    def test_nome_partido_em_pedacos_continua_funcionando(self):
        calls, ultimo = {}, [None]
        for nome in ("write_", "file"):
            RouterClient._juntar_chamada(calls, {"index": 0, "id": "x", "function": {"name": nome}}, ultimo)
        self.assertEqual(calls[0]["function"]["name"], "write_file")

    def test_erro_no_meio_do_stream_vira_erro_claro(self):
        self.r9.modo_stream = "erro"
        with self.assertRaises(ModelError) as ctx:
            self.cliente().complete([{"role": "user", "content": "x"}], self.TOOLS, on_token=lambda t: None)
        self.assertIn("erro no stream", str(ctx.exception))
        self.assertIn("provider exploded", str(ctx.exception))


class SessaoTests(unittest.TestCase):
    def montar(self, comportamento, **extra):
        r9 = Roteador9Falso(comportamento)
        self.addCleanup(r9.fechar)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.r9 = r9
        return CoreSessionClient(cfg_para(tmp.name, r9, **extra))

    def sessao(self, c, titulo="LunderCode - Programação · x"):
        return c.criar_sessao(titulo, pasta=self.root)["id"]

    def test_modelo_obediente_grava_e_nao_recebe_lembrete(self):
        c = self.montar(modelo_obediente)
        r = c.enviar(self.sessao(c), PEDIDO, pedido=PEDIDO, timeout=20)
        self.assertEqual((self.root / "index.html").read_text(encoding="utf-8"), HTML)
        self.assertEqual(r["arquivos"], ["index.html"])
        self.assertEqual(len(self.r9.pedidos), 2)
        self.assertNotIn("ainda não gravou", json.dumps(self.r9.pedidos[-1]["corpo"]["messages"], ensure_ascii=False))

    def test_modelo_preguicoso_recebe_lembrete_e_grava(self):
        c = self.montar(modelo_preguicoso)
        tokens = []
        r = c.enviar(self.sessao(c), PEDIDO, pedido=PEDIDO, timeout=20, on_token=tokens.append)
        self.assertEqual((self.root / "index.html").read_text(encoding="utf-8"), HTML)
        self.assertEqual(r["arquivos"], ["index.html"])
        self.assertNotIn("```html", "".join(tokens))      # o código colado no chat não aparece repetido na tela
        self.assertIn("index.html criado", "".join(tokens))
        self.assertNotIn("Salvei automaticamente", r["resposta"])

    def test_modelo_teimoso_tem_o_bloco_salvo_e_a_pessoa_e_avisada(self):
        c = self.montar(modelo_teimoso)
        tokens = []
        r = c.enviar(self.sessao(c), PEDIDO, pedido=PEDIDO, timeout=20, on_token=tokens.append)
        self.assertEqual((self.root / "index.html").read_text(encoding="utf-8"), HTML)
        self.assertEqual(r["arquivos"], ["index.html"])
        self.assertIn("Salvei automaticamente index.html", r["resposta"])
        self.assertIn("Salvei automaticamente index.html", "".join(tokens))   # o aviso chega ao chat, não só ao retorno
        self.assertEqual(len(self.r9.pedidos), 3)                           # resposta + 2 lembretes

    def test_sem_codigo_e_sem_ferramenta_diz_a_verdade(self):
        c = self.montar(modelo_sem_codigo)
        r = c.enviar(self.sessao(c), PEDIDO, pedido=PEDIDO, timeout=20)
        self.assertEqual(r["arquivos"], [])
        self.assertIn("Nenhum arquivo foi gravado", r["resposta"])
        self.assertEqual(list(self.root.glob("*.html")), [])

    def test_pergunta_nao_recebe_lembrete(self):
        c = self.montar(modelo_sem_codigo)
        r = c.enviar(self.sessao(c), "o que é HTML?", pedido="o que é HTML?", timeout=20)
        self.assertEqual(len(self.r9.pedidos), 1)
        self.assertNotIn("Nenhum arquivo foi gravado", r["resposta"])

    def test_a_instrucao_embutida_no_prompt_nao_conta_como_pedido(self):
        c = self.montar(modelo_sem_codigo)
        prompt = "Se mexer em arquivos, diga quais. Modo de programação: implemente código.\n\nPedido do usuário:\nbom dia"
        c.enviar(self.sessao(c), prompt, pedido="bom dia", timeout=20)
        self.assertEqual(len(self.r9.pedidos), 1)

    def test_sessao_somente_leitura_nunca_grava(self):
        c = self.montar(modelo_teimoso)
        sid = c.criar_sessao("LunderCode · analista de segurança", pasta=self.root)["id"]
        c.enviar(sid, PEDIDO, pedido=PEDIDO, timeout=20)
        self.assertEqual(list(self.root.glob("*.html")), [])

    def test_second_brain_nao_recebe_ferramentas_de_escrita(self):
        c = self.montar(modelo_obediente)
        self.assertFalse(c._sessions[c.criar_sessao("LunderCode · Second Brain")["id"]]["tools_enabled"])
        self.assertFalse(c._sessions[c.criar_sessao("LunderCode · Second Brain", ferramentas=False)["id"]]["tools_enabled"])
        self.assertTrue(c._sessions[c.criar_sessao("LunderCode - Programação · x")["id"]]["tools_enabled"])
        self.assertTrue(c._sessions[c.criar_sessao("qualquer coisa", ferramentas=True)["id"]]["tools_enabled"])
        self.assertFalse(c._sessions[c.criar_sessao("LunderCode - Chat · oi", ferramentas=False)["id"]]["tools_enabled"])

    def test_conversa_que_comecou_sem_ferramentas_pode_ganhar_ferramentas(self):
        c = self.montar(modelo_obediente)
        sid = self.sessao(c, "LunderCode - Chat · oi")
        self.assertFalse(c.tem_ferramentas(sid))
        c.enviar(sid, "oi", pedido="oi", timeout=20)
        self.assertNotIn("tools", self.r9.pedidos[-1]["corpo"])
        self.assertTrue(c.habilitar_ferramentas(sid))
        self.assertIn("write_file", c._sessions[sid]["messages"][0]["content"])
        c.enviar(sid, PEDIDO, pedido=PEDIDO, timeout=20)
        self.assertEqual((self.root / "index.html").read_text(encoding="utf-8"), HTML)

    def test_configurado_nao_exige_chave_do_9router(self):
        c = self.montar(modelo_obediente)
        self.assertTrue(c.configurado()["ok"], c.configurado())

    def test_argumentos_cortados_viram_erro_claro_para_o_modelo(self):
        vistos = []

        def cortado(corpo, n):
            if n == 1:
                return {"role": "assistant", "content": "", "tool_calls": [
                    {"id": "c1", "type": "function", "function": {"name": "write_file", "arguments": '{"path":"a.html","content":"<h1>'}}]}
            vistos.append([m for m in corpo["messages"] if m["role"] == "tool"][-1]["content"])
            return {"role": "assistant", "content": "ok"}
        c = self.montar(cortado)
        c.enviar(self.sessao(c), "bom dia", pedido="bom dia", timeout=20)
        self.assertIn("JSON válido", vistos[0])

    def test_ferramenta_desconhecida_lista_as_validas(self):
        def estranho(corpo, n):
            if n == 1:
                return {"role": "assistant", "content": "", "tool_calls": [chamada("criar_arquivo", {"x": 1}, "c1")]}
            return {"role": "assistant", "content": "ok"}
        c = self.montar(estranho)
        c.enviar(self.sessao(c), "bom dia", pedido="bom dia", timeout=20)
        tool = [m for m in c._sessions[next(iter(c._sessions))]["messages"] if m["role"] == "tool"][0]["content"]
        self.assertIn("criar_arquivo", tool)
        self.assertIn("write_file", tool)

    def test_duas_mensagens_na_mesma_sessao_nunca_rodam_juntas(self):
        ativos, pico = [0], [0]
        trava = threading.Lock()

        def lento(corpo, n):
            with trava:
                ativos[0] += 1
                pico[0] = max(pico[0], ativos[0])
            time.sleep(0.25)
            with trava:
                ativos[0] -= 1
            return {"role": "assistant", "content": "ok"}
        c = self.montar(lento)
        sid = self.sessao(c)
        ts = [threading.Thread(target=lambda: c.enviar(sid, "bom dia", pedido="bom dia", timeout=20)) for _ in range(2)]
        [t.start() for t in ts]
        [t.join(10) for t in ts]
        self.assertEqual(pico[0], 1)


class EngineLembreteTests(unittest.TestCase):
    def test_tarefa_que_pede_arquivo_e_recebe_so_texto_ganha_lembrete(self):
        class Cliente:
            def __init__(self):
                self.n = 0

            def complete(self, messages, tools, timeout=120, model=None, on_token=None):
                self.n += 1
                if any(m.get("role") == "tool" for m in messages):
                    return {"content": "Criei o index.html."}, "fake"
                if any("ainda não gravou" in str(m.get("content")) for m in messages):
                    return {"content": "", "tool_calls": [grava_html()]}, "fake"
                return {"content": "Segue o código:\n```html\n" + HTML + "```"}, "fake"
        with tempfile.TemporaryDirectory() as d:
            engine = CoreEngine({"core_max_passos": 6, "core_timeout": 10, "core_model_timeout": 10, "core_max_sessoes": 2})
            engine.store = SessionStore(Path(d) / "s.db")
            engine.client = Cliente()
            sid = engine.start(PEDIDO, Path(d))["id"]
            limite = time.time() + 8
            while time.time() < limite and engine.status(sid)["state"] not in ("completed", "error", "limit"):
                time.sleep(0.05)
            st = engine.status(sid)
            self.assertEqual(st["state"], "completed", st.get("error"))
            self.assertEqual((Path(d) / "index.html").read_text(encoding="utf-8"), HTML)
            self.assertTrue(any(e["type"] == "nudge" for e in st["events"]))


class GerenciadorSegueOEnderecoDosAjustesTests(unittest.TestCase):
    def test_estado_usa_router9_url_e_nao_so_a_porta_padrao(self):
        r9 = Roteador9Falso(modelo_obediente)
        self.addCleanup(r9.fechar)
        with tempfile.TemporaryDirectory() as d:
            cfg = Config(Path(d) / "c.json")
            cfg.atualizar({"router9_url": r9.url})
            com_cfg = Gerenciador9Router(Path(d), cfg=cfg).estado()
            sem_cfg = Gerenciador9Router(Path(d), porta=1).estado()      # o comportamento antigo: olhava só a porta fixa
        self.assertTrue(com_cfg["respondendo"])
        self.assertIn(str(r9.srv.server_address[1]), com_cfg["url"])
        self.assertFalse(sem_cfg["respondendo"])

    def test_endereco_remoto_fora_do_ar_nao_tenta_subir_9router_local(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = Config(Path(d) / "c.json")
            cfg.atualizar({"router9_url": "http://192.0.2.1:20128/v1"})
            with mock.patch("lundercode.router9_processo.subprocess.Popen") as popen:
                r = Gerenciador9Router(Path(d), cfg=cfg).iniciar(timeout=1)
        self.assertFalse(r["ok"])
        popen.assert_not_called()
        self.assertIn("não é deste aparelho", r["texto"])


class ChatServidorTests(unittest.TestCase):
    """O mesmo servidor atende PC e celular: pedido de arquivo no chat comum tem de virar arquivo."""

    def setUp(self):
        patcher = mock.patch.dict(os.environ, {"LUNDERCODE_DETECTAR_9ROUTER": "1"})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.r9 = Roteador9Falso(modelo_obediente)
        self.addCleanup(self.r9.fechar)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        web = Path(self.tmp.name) / "web"
        web.mkdir()
        (web / "index.html").write_text("<html>__TOKEN__</html>", encoding="utf-8")
        self.trabalho = Path(self.tmp.name) / "trabalho"
        self.trabalho.mkdir()
        self.cfg = Config(Path(self.tmp.name) / "config.json")
        self.cfg.atualizar({"pasta_trabalho": str(self.trabalho), "router9_url": self.r9.url, "router9_combo": "arsenal",
                            "router9_chave": "", "gemini_chave": ""})
        self.app = Aplicativo(web, self.cfg)
        self.servidor = criar_servidor(self.app, 0)
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()
        self.addCleanup(self.servidor.server_close)
        self.addCleanup(self.servidor.shutdown)
        self.addCleanup(self.app.terminais.fechar_todas)

    def chat(self, texto, **extra):
        corpo = {"mensagens": [{"role": "user", "content": texto}], "conversa_id": "conv", **extra}
        req = urllib.request.Request(f"http://127.0.0.1:{self.servidor.server_address[1]}/api/chat", method="POST",
                                     data=json.dumps(corpo).encode(),
                                     headers={"Content-Type": "application/json", "X-LunderCode-Token": self.app.token})
        eventos, atual = [], None
        with urllib.request.urlopen(req, timeout=60) as r:
            for bruto in r:
                linha = bruto.decode().rstrip("\n")
                if linha.startswith("event:"):
                    atual = linha[6:].strip()
                elif linha.startswith("data:") and atual != "ping":
                    eventos.append((atual, json.loads(linha[5:])))
        return eventos

    def arquivos(self):
        return sorted(p.name for p in self.trabalho.iterdir() if p.is_file())

    def chats_no_router(self):
        """Pedidos do Core com ferramentas (a análise de fundo do Second Brain também passa pelo 9Router, sem ferramentas)."""
        return [p for p in self.r9.pedidos if p["corpo"].get("tools")]

    def test_chat_comum_com_pedido_de_arquivo_cria_o_arquivo_sem_modo_programador_e_sem_chave(self):
        ev = self.chat(PEDIDO)
        nomes = [e for e, _ in ev]
        self.assertIn("aviso", nomes)
        meta = dict(ev)["meta"]
        self.assertEqual(meta["motor"], "core")
        self.assertEqual((self.trabalho / "index.html").read_text(encoding="utf-8"), HTML)
        self.assertEqual(dict(ev)["fim"]["arquivos"], ["index.html"])
        self.assertIsNone(self.r9.pedidos[0]["auth"])
        self.assertNotIn("erro", nomes)

    def test_modo_programador_ligado_tambem_funciona_sem_chave(self):
        ev = self.chat(PEDIDO, modo_codigo=True)
        self.assertEqual((self.trabalho / "index.html").read_text(encoding="utf-8"), HTML)
        self.assertNotIn("erro", [e for e, _ in ev])

    def test_pergunta_continua_no_chat_comum(self):
        ev = self.chat("Como faço um HTML?")
        self.assertEqual(self.chats_no_router(), [])
        self.assertNotEqual(dict(ev).get("meta", {}).get("motor"), "core")
        self.assertEqual(self.arquivos(), [])

    def test_ajuste_desliga_a_subida_automatica(self):
        self.cfg.atualizar({"core_auto_arquivos": False})
        self.chat(PEDIDO)
        self.assertEqual(self.chats_no_router(), [])
        self.assertEqual(self.arquivos(), [])

    def test_sem_9router_o_chat_segue_como_antes(self):
        self.r9.fechar()
        ev = self.chat(PEDIDO)
        self.assertNotEqual(dict(ev).get("meta", {}).get("motor"), "core")
        self.assertEqual(self.arquivos(), [])

    def test_continuacao_da_conversa_de_programacao_fica_no_core(self):
        self.chat(PEDIDO)
        antes = len(self.r9.pedidos)
        self.chat("agora deixe o título azul")           # sem verbo de criação: só continua a conversa de programação
        self.assertGreater(len(self.r9.pedidos), antes)

    def test_conversa_comum_no_core_ganha_ferramentas_quando_pede_arquivo(self):
        ev = self.chat("oi, tudo bem?", modelo="9router/arsenal")    # modelo do 9Router escolhido no menu: Core sem ferramentas
        self.assertEqual(dict(ev)["meta"]["motor"], "core")
        self.assertNotIn("tools", self.r9.pedidos[-1]["corpo"])
        self.chat(PEDIDO, modelo="9router/arsenal")
        self.assertEqual((self.trabalho / "index.html").read_text(encoding="utf-8"), HTML)

    def test_cerebro_em_segundo_plano_nao_escreve_arquivos(self):
        self.app.cerebro.aprender_em_segundo_plano = lambda *a, **k: None
        sid = self.app.orquestrador.cliente.criar_sessao("LunderCode · Second Brain", ferramentas=False)["id"]
        self.assertFalse(self.app.orquestrador.cliente.tem_ferramentas(sid))

    def test_desconexao_do_navegador_nao_cancela_e_a_tarefa_termina(self):
        def lento(corpo, n):
            time.sleep(0.6)
            return modelo_obediente(corpo, n)
        self.r9.comportamento = lento
        req = urllib.request.Request(f"http://127.0.0.1:{self.servidor.server_address[1]}/api/chat", method="POST",
                                     data=json.dumps({"mensagens": [{"role": "user", "content": PEDIDO}], "conversa_id": "x"}).encode(),
                                     headers={"Content-Type": "application/json", "X-LunderCode-Token": self.app.token})
        r = urllib.request.urlopen(req, timeout=30)
        r.fp.raw._sock.shutdown(2) if hasattr(r.fp, "raw") and hasattr(r.fp.raw, "_sock") else r.close()
        r.close()                                          # o celular «sumiu» no meio da tarefa
        limite = time.time() + 15
        while time.time() < limite and not (self.trabalho / "index.html").exists():
            time.sleep(0.1)
        self.assertEqual((self.trabalho / "index.html").read_text(encoding="utf-8"), HTML)


if __name__ == "__main__":
    unittest.main()
