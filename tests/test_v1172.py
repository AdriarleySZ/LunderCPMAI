"""Regressões da 1.17.2: resposta vazia do OpenCode, erro real do provedor e cérebro da Empresa.

Cobre as duas causas do "não consegui concluir: o agente terminou sem texto de resposta":
- a listagem de mensagens vinha em ordem crescente (as mais antigas), então tarefas longas
  perdiam a resposta final;
- falhas do provedor (ECONNREFUSED/401/limite) chegavam como "sem texto".

E cobre o que o usuário pediu para o Modo Empresa: CEO num modelo específico do 9Router,
revisão/melhoria do CEO antes da entrega e roteamento barato → forte.
"""

import json
import os
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("LUNDERCODE_DETECTAR_9ROUTER", "0")

from lundercode import roteador9
from lundercode.config import PADRAO
from lundercode.opencode import ClienteOpenCode, ErroOpenCode, _descrever_erro
from lundercode.roteador import Roteador
from tests.test_empresa import BaseEmpresa, cfg_padrao


# ---------------------------------------------------------------------------
# Servidor OpenCode 2 falso: guarda as mensagens e respeita order/limit.
# ---------------------------------------------------------------------------

class OpenCodeFalso(BaseHTTPRequestHandler):
    mensagens: list = []
    prompts: list = []
    resumo: str = ""          # texto que o servidor devolve no pedido de resumo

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
        url = urlparse(self.path)
        if url.path == "/api/info":
            return self._json({"version": "2.1.3", "urls": ["http://127.0.0.1"]})
        if url.path.endswith("/message"):
            q = parse_qs(url.query)
            limite = int((q.get("limit") or ["40"])[0])
            ordem = (q.get("order") or ["asc"])[0]
            dados = list(type(self).mensagens)
            dados = list(reversed(dados))[:limite] if ordem == "desc" else dados[:limite]
            return self._json({"data": dados})
        return self._json({"erro": "rota desconhecida"}, 404)

    def do_POST(self):
        url = urlparse(self.path)
        tamanho = int(self.headers.get("Content-Length") or 0)
        corpo = json.loads(self.rfile.read(tamanho) or b"{}") if tamanho else {}
        if url.path.endswith("/prompt"):
            texto = str(corpo.get("text") or "")
            type(self).prompts.append(texto)
            if "Responda apenas em texto" in texto and type(self).resumo:
                type(self).mensagens.append({
                    "type": "assistant",
                    "time": {"created": time.time() * 1000.0},
                    "content": [{"type": "text", "text": type(self).resumo}],
                })
            return self._json({"data": {"id": "msg_prompt"}})
        if "/wait" in url.path:
            return self._vazio()
        if "/model" in url.path or "/agent" in url.path:
            return self._vazio()
        return self._json({"erro": "rota desconhecida"}, 404)


def _texto(texto, quando=None):
    return {"type": "assistant", "time": {"created": quando or time.time() * 1000.0},
            "content": [{"type": "text", "text": texto}], "finish": "stop"}


def _ferramenta(quando=None, erro=None):
    msg = {"type": "assistant", "time": {"created": quando or time.time() * 1000.0},
           "content": [{"type": "tool", "tool": "edit"}], "finish": "tool-calls"}
    if erro:
        msg["finish"] = "error"
        msg["error"] = erro
    return msg


class TestRespostaVazia(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.servidor = ThreadingHTTPServer(("127.0.0.1", 0), OpenCodeFalso)
        cls.porta = cls.servidor.server_address[1]
        threading.Thread(target=cls.servidor.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.servidor.shutdown()
        cls.servidor.server_close()

    def setUp(self):
        OpenCodeFalso.mensagens = []
        OpenCodeFalso.prompts = []
        OpenCodeFalso.resumo = ""
        self.cfg = {"opencode_url": f"http://127.0.0.1:{self.porta}", "opencode_senha": "",
                    "opencode_usuario": "opencode", "opencode_modelo": "opencode/teste"}
        self.c = ClienteOpenCode(self.cfg)
        self.c.pasta_ativa = Path(tempfile.mkdtemp())
        self.assertTrue(self.c.saude()["ok"])

    def test_tarefa_longa_devolve_a_resposta_final(self):
        # 45 mensagens: a resposta final é a última. Com order=asc&limit=30 ela ficava de fora.
        inicio = time.time() * 1000.0
        for i in range(44):
            OpenCodeFalso.mensagens.append(_ferramenta(inicio - 1000 + i))
        OpenCodeFalso.mensagens.append(_texto("RESPOSTA FINAL DA TAREFA", inicio + 500))
        r = self.c.enviar("ses_1", "faça a tarefa", timeout=5)
        self.assertEqual(r["resposta"], "RESPOSTA FINAL DA TAREFA")

    def test_erro_do_provedor_nao_vira_sem_texto(self):
        OpenCodeFalso.mensagens.append(_ferramenta(erro={
            "type": "provider.transport",
            "message": "ECONNREFUSED: Unable to connect. Is the computer able to access the url?"}))
        with self.assertRaises(ErroOpenCode) as ctx:
            self.c.enviar("ses_1", "faça a tarefa", timeout=5)
        texto = str(ctx.exception)
        self.assertIn("não respondeu", texto)
        self.assertIn("9Router", texto)
        # não pediu resumo: o erro é do provedor, não falta de frase final
        self.assertFalse(any("Responda apenas em texto" in p for p in OpenCodeFalso.prompts))

    def test_agente_que_so_usou_ferramentas_recebe_pedido_de_resumo(self):
        OpenCodeFalso.resumo = "Resumo: implementei a função e os testes passaram."
        OpenCodeFalso.mensagens.append(_ferramenta())
        r = self.c.enviar("ses_1", "faça a tarefa", timeout=5)
        self.assertEqual(r["resposta"], OpenCodeFalso.resumo)
        self.assertEqual(sum("Responda apenas em texto" in p for p in OpenCodeFalso.prompts), 1)

    def test_texto_antigo_da_sessao_nao_e_devolvido_como_resultado(self):
        # Texto de um prompt anterior (bem antes) + mensagem nova só com ferramentas.
        OpenCodeFalso.mensagens.append(_texto("RESPOSTA ANTIGA", time.time() * 1000.0 - 120_000))
        OpenCodeFalso.mensagens.append(_ferramenta())
        r = self.c.enviar("ses_1", "nova tarefa", timeout=5)
        self.assertNotEqual(r["resposta"], "RESPOSTA ANTIGA")
        self.assertEqual(r["resposta"], "")

    def test_descrever_erro_traduz_os_casos_reais(self):
        casos = [
            ({"type": "provider.transport", "message": "ECONNREFUSED"}, "não respondeu"),
            ({"type": "aborted", "message": "Step interrupted"}, "interrompida"),
            ({"type": "provider.auth", "message": "401 Unauthorized"}, "autenticação"),
            ({"type": "provider.rate", "message": "429 too many requests"}, "limite de uso"),
            ({"type": "timeout", "message": "timed out"}, "não respondeu a tempo"),
            ({"type": "model.notfound", "message": "model not found"}, "não reconheceu o modelo"),
        ]
        for erro, esperado in casos:
            with self.subTest(erro=erro):
                self.assertIn(esperado, _descrever_erro({"error": erro}))
        self.assertEqual(_descrever_erro({}), "")


# ---------------------------------------------------------------------------
# 9Router: modelos individuais escolhidos nos Ajustes
# ---------------------------------------------------------------------------

class TestModelosReferenciados(unittest.TestCase):
    def test_extrai_e_deduplica_os_modelos_citados(self):
        cfg = {
            "empresa_ceo_modelo": "9router/kilo/deepseek/deepseek-v4.1-flash",
            "empresa_executivos": "9router/arsenal",
            "modelo_barato": "9router/oc/deepseek-v4.1-flash-free",
            "modelo_forte": "9router/kilo/deepseek/deepseek-v4-pro",
            "modelo_medio": "",
            "revisor_modelo": "opencode/outro",
            "router9_modelos": "9router/glm/glm-5\nkilo/outro/modelo, 9router/kilo/deepseek/deepseek-v4.1-flash",
        }
        ids = roteador9.modelos_referenciados(cfg)
        self.assertEqual(ids, [
            "kilo/deepseek/deepseek-v4.1-flash", "arsenal", "oc/deepseek-v4.1-flash-free",
            "kilo/deepseek/deepseek-v4-pro", "glm/glm-5", "kilo/outro/modelo",
        ])

    def test_config_opencode_injeta_o_modelo_do_ceo(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = {"router9_url": "http://127.0.0.1:20128/v1", "router9_combo": "arsenal",
                   "router9_chave": "sk-teste",
                   "empresa_ceo_modelo": "9router/kilo/deepseek/deepseek-v4.1-flash",
                   "opencode_config_global_arquivo": str(Path(tmp) / "nao-existe.json")}
            conf = roteador9.config_opencode(cfg, ["arsenal"])
            modelos = conf["provider"]["9router"]["models"]
            self.assertIn("arsenal", modelos)
            self.assertIn("kilo/deepseek/deepseek-v4.1-flash", modelos)

    def test_em_uso_reconhece_o_modelo_do_ceo(self):
        self.assertTrue(roteador9.em_uso({"empresa_ceo_modelo": "9router/kilo/x"}))
        self.assertTrue(roteador9.em_uso({"router9_modelos": "kilo/x"}))
        self.assertFalse(roteador9.em_uso({}))


class TestCatalogoDoCeo(BaseEmpresa):
    def test_descobrir_cataloga_apenas_o_modelo_citado(self):
        self.cfg["router9_ativo"] = "sim"
        self.cfg["empresa_ceo_modelo"] = "9router/kilo/deepseek/deepseek-v4.1-flash"
        original = roteador9.listar_modelos
        roteador9.listar_modelos = lambda cfg, timeout=4.0: {
            "ok": True, "combos": ["arsenal"], "erro": "",
            "modelos": ["arsenal", "kilo/deepseek/deepseek-v4.1-flash", "kilo/nao-citado/modelo"],
        }
        try:
            self.rh.descobrir()
        finally:
            roteador9.listar_modelos = original
        ids = {e["id"]: e for e in self.rh.catalogo()}
        self.assertIn("9router/kilo/deepseek/deepseek-v4.1-flash", ids)
        self.assertTrue(ids["9router/kilo/deepseek/deepseek-v4.1-flash"]["conectado"])
        self.assertNotIn("9router/kilo/nao-citado/modelo", ids)
        self.assertIn("9router/arsenal", ids)


# ---------------------------------------------------------------------------
# Empresa: CEO no modelo escolhido, revisão antes da entrega e camadas
# ---------------------------------------------------------------------------

class TestEmpresa1172(BaseEmpresa):
    def test_ceo_usa_o_modelo_fixado_nos_ajustes(self):
        self.cfg["empresa_ceo_modelo"] = "opencode/deepseek-v4.1-flash-free"
        self.rh.descobrir()
        escolha = self.empresa._escolher_executivo("ceo")
        self.assertEqual(escolha["modelo"], "opencode/deepseek-v4.1-flash-free")
        self.assertIn("CEO fixado", escolha["motivo"])
        # operações/qualidade continuam seguindo o RH
        self.assertNotEqual(self.empresa._escolher_executivo("operacoes")["motivo"], escolha["motivo"])

    def test_ceo_fixado_e_usado_na_chamada_real(self):
        self.cfg["empresa_ceo_modelo"] = "opencode/minimax-m2.5-free"
        self.rh.descobrir()
        usados = []
        original = self.cliente.enviar

        def enviar(sessao, texto, agente="", modelo="", esperar=True, timeout=600.0, sistema=""):
            usados.append(modelo)
            return original(sessao, texto, agente, modelo, esperar, timeout, sistema)

        self.cliente.enviar = enviar
        r = self.empresa._chamar_executivo_com_json("ceo", "Você é o CEO de uma empresa. Responda em JSON", 2)
        self.assertEqual(r["modelo"], "opencode/minimax-m2.5-free")
        self.assertEqual(usados, ["opencode/minimax-m2.5-free"])

    def test_revisao_do_ceo_executa_melhoria_antes_de_entregar(self):
        self.cfg["empresa_ceo_modelo"] = "opencode/deepseek-v4.1-flash-free"
        self.rh.descobrir()
        revisoes = {"n": 0}
        original = self.cliente.enviar

        def enviar(sessao, texto, agente="", modelo="", esperar=True, timeout=600.0, sistema=""):
            if "Antes da entrega, revise" in texto:
                revisoes["n"] += 1
                if revisoes["n"] == 1:
                    r = {"aprovado": False, "justificativa": "falta um teste de borda",
                         "melhorias": [{"titulo": "Testar lista vazia", "descricao": "criar teste",
                                        "criterios_aceitacao": ["o teste passa"]}]}
                else:
                    r = {"aprovado": True, "melhorias": [], "justificativa": "agora está bom"}
                return {"ok": True, "resposta": json.dumps(r)}
            return original(sessao, texto, agente, modelo, esperar, timeout, sistema)

        self.cliente.enviar = enviar
        self.empresa.iniciar("Criar uma função de soma com testes", pasta=self.pasta)
        p = self.esperar_fim(60)
        self.assertEqual(p["estado"], "concluido")
        self.assertEqual(revisoes["n"], 2)
        do_ceo = [t for t in p["tarefas"] if t.get("origem") == "ceo"]
        self.assertEqual(len(do_ceo), 1)
        self.assertEqual(do_ceo[0]["estado"], "concluida")
        self.assertEqual(do_ceo[0]["modelo"], "opencode/deepseek-v4.1-flash-free")

    def test_revisao_desligada_nao_chama_o_ceo(self):
        self.cfg["empresa_ceo_revisao"] = False
        chamadas = []
        original = self.cliente.enviar

        def enviar(sessao, texto, agente="", modelo="", esperar=True, timeout=600.0, sistema=""):
            if "Antes da entrega, revise" in texto:
                chamadas.append(texto)
            return original(sessao, texto, agente, modelo, esperar, timeout, sistema)

        self.cliente.enviar = enviar
        self.empresa.iniciar("Criar uma função de soma com testes", pasta=self.pasta)
        p = self.esperar_fim(60)
        self.assertEqual(p["estado"], "concluido")
        self.assertEqual(chamadas, [])

    def test_camadas_escolhem_modelo_por_dificuldade(self):
        self.cfg["modelo_barato"] = "opencode/minimax-m2.5-free"
        self.cfg["modelo_medio"] = "opencode/deepseek-v4.1-flash-free"
        self.cfg["modelo_forte"] = "opencode/deepseek-v4.1-flash-free"
        tarefas = self.empresa._montar_tarefas([
            {"titulo": "Ajustar o texto do botão", "descricao": "troque o rótulo",
             "cargo": "programador"},
            {"titulo": "Corrigir vulnerabilidade de XSS", "descricao": "sanitizar a entrada",
             "cargo": "programador"},
        ])
        self.assertEqual(tarefas[0]["categoria"], "edicao")
        self.assertEqual(tarefas[0]["modelo"], "opencode/minimax-m2.5-free")
        self.assertEqual(tarefas[1]["categoria"], "seguranca")
        self.assertEqual(tarefas[1]["modelo"], "opencode/deepseek-v4.1-flash-free")

    def test_falha_de_infraestrutura_sobe_de_camada(self):
        self.cfg["modelo_barato"] = "opencode/minimax-m2.5-free"
        self.cfg["modelo_forte"] = "opencode/deepseek-v4.1-flash-free"
        self.rh.descobrir()
        t = self.empresa._montar_tarefas([
            {"titulo": "Ajustar o texto do botão", "descricao": "troque o rótulo",
             "cargo": "programador"}])[0]
        self.assertEqual(t["modelo"], "opencode/minimax-m2.5-free")
        tentativas = {"n": 0}

        def executar_no_lab(p, tarefa, timeout, instrucao):
            tentativas["n"] += 1
            if tentativas["n"] == 1:
                tarefa["erro"] = "o provedor do modelo não respondeu (conexão recusada)"
                return False
            tarefa["resultado"] = "feito"
            tarefa["arquivos"] = []
            return True

        self.empresa._executar_no_lab = executar_no_lab
        self.empresa._revisar = lambda p, tarefa, timeout: {
            "aprovado": True, "problemas": [], "justificativa": "ok"}
        self.empresa.transicionar(t, "planejada")
        self.empresa.transicionar(t, "aguardando_execucao")
        self.empresa._executar_e_revisar({"id": "p", "pasta": str(self.pasta)}, t, 1)
        self.assertEqual(t["estado"], "concluida")
        self.assertEqual(t["modelo"], "opencode/deepseek-v4.1-flash-free")
        self.assertEqual(tentativas["n"], 2)


# ---------------------------------------------------------------------------
# Configuração e interface
# ---------------------------------------------------------------------------

class TestConfiguracao1172(unittest.TestCase):
    def test_novas_chaves_existem_com_padroes_seguros(self):
        self.assertEqual(PADRAO["empresa_ceo_modelo"], "")
        self.assertTrue(PADRAO["empresa_ceo_revisao"])
        self.assertEqual(PADRAO["empresa_ceo_max_melhorias"], 2)
        self.assertEqual(PADRAO["router9_modelos"], "")

    def test_ajustes_tem_os_campos_novos(self):
        raiz = Path(__file__).resolve().parents[1]
        html = (raiz / "web" / "index.html").read_text(encoding="utf-8")
        for nome in ("empresa_ceo_modelo", "empresa_ceo_revisao", "empresa_ceo_max_melhorias",
                     "modelo_barato", "modelo_medio", "modelo_forte", "router9_modelos"):
            self.assertIn(f'name="{nome}"', html)
        self.assertIn('id="modelos-lista"', html)

    def test_roteador_sobe_uma_camada_por_falha(self):
        cfg = {"modelo_barato": "a/barato", "modelo_medio": "b/medio", "modelo_forte": "c/forte"}
        r = Roteador(cfg)
        self.assertEqual(r.escolher("edicao")[0], "a/barato")
        self.assertEqual(r.escolher("edicao", tentativa=1)[0], "b/medio")
        self.assertEqual(r.escolher("edicao", tentativa=2)[0], "c/forte")


if __name__ == "__main__":
    unittest.main()
