"""Seleção do modelo do chat: o que o menu escolhe é o que o servidor usa, e fica salvo."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from lundercode import gemini as G, servidor  # noqa: E402
from lundercode.config import Config  # noqa: E402
from test_lundercode import Base, sse  # noqa: E402

MSG = {"mensagens": [{"role": "user", "content": "oi"}]}


class TestModeloChat(Base):
    def setUp(self):
        self.app.cfg.atualizar({"gemini_chave": "AIzaTESTE", "chat_modelo": ""})

    def tearDown(self):
        self.app.cfg.atualizar({"gemini_chave": "", "chat_modelo": ""})

    def _gemini(self, corpo):
        usados = []

        def falso(self_, modelo, msgs, opcoes=None):
            usados.append(modelo)
            return iter(["Oi", "!"])

        with mock.patch.object(G.Gemini, "conversar", falso):
            ev = sse(self.pedir("/api/chat", {**MSG, **corpo}))
        return ev, usados

    def test_modelo_gemini_escolhido_chega_ao_gemini_e_aparece_no_meta(self):
        ev, usados = self._gemini({"modelo": "gemini-3.6-flash"})
        self.assertEqual(usados, ["gemini-3.6-flash"])
        meta = next(d for e, d in ev if e == "meta")
        self.assertEqual((meta["motor"], meta["modelo"]), ("gemini", "gemini-3.6-flash"))

    def test_chat_gemini_termina_com_evento_fim(self):
        ev, _ = self._gemini({"modelo": "gemini-3.6-flash"})
        nomes = [e for e, _ in ev]
        self.assertIn("fim", nomes)
        self.assertNotIn("erro", nomes)

    def test_modelo_salvo_vale_quando_o_pedido_nao_traz_modelo(self):
        self.app.cfg.atualizar({"chat_modelo": "gemini-3.5-flash-lite"})
        _, usados = self._gemini({})
        self.assertEqual(usados, ["gemini-3.5-flash-lite"])

    def test_modelo_escolhido_em_ajustes_vale_no_chat(self):
        """Bug real: Ajustes gravava gemini_modelo, mas o chat lia a chave antiga «modelo» e usava sempre o 3.8."""
        self.app.cfg.atualizar({"gemini_modelo": "gemini-3.5-flash-lite"})
        try:
            ev, usados = self._gemini({"motor": "gemini"})
            self.assertEqual(usados, ["gemini-3.5-flash-lite"])
            self.assertEqual(next(d for e, d in ev if e == "meta")["modelo"], "gemini-3.5-flash-lite")
        finally:
            self.app.cfg.atualizar({"gemini_modelo": "gemini-3.8-flash"})

    def test_modelo_do_pedido_vence_o_salvo(self):
        self.app.cfg.atualizar({"chat_modelo": "gemini-3.5-flash-lite"})
        _, usados = self._gemini({"modelo": "gemini-3.8-flash"})
        self.assertEqual(usados, ["gemini-3.8-flash"])

    def test_automatico_usa_o_modelo_padrao_do_gemini(self):
        _, usados = self._gemini({"motor": "gemini"})
        self.assertEqual(usados, [self.app.cfg["gemini_modelo"]])

    def test_modelo_do_9router_vai_para_o_core_com_escolha_explicita(self):
        chamadas = []

        def falso(self_, mensagens, escolhido, comp, codigo, conversa_id="", memoria_texto="", explicito=False):
            chamadas.append((escolhido, codigo, explicito))
            self_._sse("fim", {})

        self.app.cfg.atualizar({"router9_chave": "k"})
        with mock.patch.object(servidor.Handler, "_chat_core", falso):
            sse(self.pedir("/api/chat", {**MSG, "modelo": "9router/arsenal", "motor": "gemini"}))
        self.assertEqual(chamadas, [("9router/arsenal", False, True)])

    def test_gemini_no_modo_programador_e_avisado_e_nao_usado(self):
        chamadas = []

        def falso(self_, mensagens, escolhido, comp, codigo, conversa_id="", memoria_texto="", explicito=False):
            chamadas.append((escolhido, codigo))
            self_._sse("fim", {})

        self.app.cfg.atualizar({"router9_chave": "k", "programador_modelo": "9router/arsenal"})
        with mock.patch.object(servidor.Handler, "_chat_core", falso):
            ev = sse(self.pedir("/api/chat", {**MSG, "modelo": "gemini-3.6-flash", "modo_codigo": True}))
        self.assertEqual(chamadas[0][1], True)
        self.assertTrue(chamadas[0][0].startswith("9router/"))
        self.assertTrue(any(e == "aviso" and "Gemini" in d["msg"] for e, d in ev))
        self.app.cfg.atualizar({"programador_modelo": ""})

    def test_openrouter_sem_chave_informa_o_erro(self):
        self.app.cfg.atualizar({"openrouter_chave": ""})
        ev = sse(self.pedir("/api/chat", {**MSG, "modelo": "openrouter/x/y:free"}))
        self.assertTrue(any(e == "erro" and "OpenRouter" in d["msg"] for e, d in ev))

    def test_api_modelos_lista_gemini_e_o_selecionado(self):
        self.app.cfg.atualizar({"chat_modelo": "gemini-3.6-flash"})
        r = json.load(self.pedir("/api/modelos"))
        ids = {m["id"]: m["provedor"] for m in r["modelos"]}
        self.assertEqual(ids.get("gemini-3.6-flash"), "gemini")
        self.assertEqual(r["selecionado"], "gemini-3.6-flash")

    def test_escolha_vai_para_a_config_publica_e_nao_mexe_nos_outros_modelos(self):
        antes = (self.app.cfg["modelo"], self.app.cfg["gemini_modelo"], self.app.cfg["programador_modelo"])
        self.pedir("/api/config", {"chat_modelo": "gemini-3.6-flash"})
        self.assertEqual(json.load(self.pedir("/api/config"))["chat_modelo"], "gemini-3.6-flash")
        self.assertEqual((self.app.cfg["modelo"], self.app.cfg["gemini_modelo"], self.app.cfg["programador_modelo"]), antes)


class TestResiliencia(Base):
    """Modelo indisponível, limite, automático por complexidade, lista dinâmica e conversa longa."""

    def setUp(self):
        self.app.cfg.atualizar({"gemini_chave": "AIzaTESTE", "chat_modelo": "", "auto_por_complexidade": False})
        self.app._gemini_lista = None

    def tearDown(self):
        self.app.cfg.atualizar({"gemini_chave": "", "chat_modelo": "", "auto_por_complexidade": False})
        self.app._gemini_lista = None

    def _rodar(self, falhas, corpo, depois=("ok",)):
        """falhas: {modelo: código HTTP} → ErroGemini antes de qualquer texto."""
        usados = []

        def falso(self_, modelo, msgs, opcoes=None):
            usados.append(modelo)
            if modelo in falhas:
                e = G.ErroGemini(f"Gemini respondeu {falhas[modelo]}")
                e.codigo = falhas[modelo]
                raise e
            yield from depois

        with mock.patch.object(G.Gemini, "conversar", falso):
            ev = sse(self.pedir("/api/chat", {**MSG, **corpo}))
        return ev, usados

    def test_modelo_indisponivel_tenta_outro_do_gemini_e_avisa(self):
        ev, usados = self._rodar({"gemini-3.6-flash": 404}, {"modelo": "gemini-3.6-flash"})
        self.assertEqual(len(usados), 2)
        self.assertNotEqual(usados[1], "gemini-3.6-flash")
        nomes = [e for e, _ in ev]
        self.assertIn("aviso", nomes)
        self.assertNotIn("erro", nomes)
        metas = [d for e, d in ev if e == "meta"]
        self.assertEqual(metas[-1]["modelo"], usados[1])           # a tela mostra o modelo que de fato respondeu
        self.assertTrue(any(e == "texto" for e, _ in ev))

    def test_limite_429_tambem_tenta_outro(self):
        ev, usados = self._rodar({"gemini-3.6-flash": 429}, {"modelo": "gemini-3.6-flash"})
        self.assertEqual(len(usados), 2)
        self.assertNotIn("erro", [e for e, _ in ev])

    def test_chave_invalida_nao_troca_de_modelo_e_mostra_o_erro(self):
        ev, usados = self._rodar({"gemini-3.6-flash": 401}, {"modelo": "gemini-3.6-flash"})
        self.assertEqual(usados, ["gemini-3.6-flash"])
        self.assertTrue(any(e == "erro" for e, _ in ev))

    def test_todos_indisponiveis_mostra_erro_claro(self):
        falhas = {m: 404 for m in G.MODELOS_GRATIS}
        ev, usados = self._rodar(falhas, {"modelo": "gemini-3.6-flash"})
        self.assertLessEqual(len(usados), 3)
        self.assertTrue(any(e == "erro" for e, _ in ev))

    def test_depois_de_comecar_a_falar_nao_troca_de_modelo(self):
        usados = []

        def falso(self_, modelo, msgs, opcoes=None):
            usados.append(modelo)
            yield "meio"
            e = G.ErroGemini("caiu no meio")
            e.codigo = 503
            raise e

        with mock.patch.object(G.Gemini, "conversar", falso):
            ev = sse(self.pedir("/api/chat", {**MSG, "modelo": "gemini-3.6-flash"}))
        self.assertEqual(usados, ["gemini-3.6-flash"])
        self.assertTrue(any(e == "erro" for e, _ in ev))

    def test_fim_traz_tempos(self):
        ev, _ = self._rodar({}, {"modelo": "gemini-3.6-flash"})
        fim = next(d for e, d in ev if e == "fim")
        self.assertIn("ttft_ms", fim)
        self.assertGreaterEqual(fim["total_ms"], fim["ttft_ms"])

    def test_automatico_por_complexidade_e_opcional(self):
        _, usados = self._rodar({}, {"motor": "gemini"})
        self.assertEqual(usados, [self.app.cfg["gemini_modelo"]])         # desligado: sempre o padrão
        self.app.cfg.atualizar({"auto_por_complexidade": True})
        ev, usados = self._rodar({}, {"motor": "gemini"})           # «oi» é trivial → modelo rápido
        self.assertEqual(usados, [servidor.MODELO_RAPIDO])
        meta = next(d for e, d in ev if e == "meta")
        self.assertTrue(meta["auto"])
        pesado = {"mensagens": [{"role": "user", "content": "Analise passo a passo, compare vantagens e desvantagens e depois implemente em python um backend com api, sql e testes. " * 4}]}
        usados = []

        def falso(self_, modelo, msgs, opcoes=None):
            usados.append(modelo)
            yield "ok"

        with mock.patch.object(G.Gemini, "conversar", falso):
            sse(self.pedir("/api/chat", {**pesado, "motor": "gemini"}))
        self.assertEqual(usados, [self.app.cfg["gemini_modelo"]])         # pedido pesado mantém o modelo padrão

    def test_escolha_explicita_vale_mesmo_com_automatico_ligado(self):
        self.app.cfg.atualizar({"auto_por_complexidade": True})
        _, usados = self._rodar({}, {"modelo": "gemini-3.8-flash"})
        self.assertEqual(usados, ["gemini-3.8-flash"])

    def test_lista_de_modelos_vem_da_chave_e_ignora_embedding_e_imagem(self):
        vistos = [{"nome": "gemini-9-flash"}, {"nome": "gemini-embedding-001"}, {"nome": "gemini-3.1-flash-lite-image"}, {"nome": "gemini-3.8-flash"}]
        with mock.patch.object(G.Gemini, "modelos", lambda self_: vistos):
            ids = {m["id"] for m in json.load(self.pedir("/api/modelos"))["modelos"] if m["provedor"] == "gemini"}
        self.assertIn("gemini-9-flash", ids)
        self.assertNotIn("gemini-embedding-001", ids)
        self.assertNotIn("gemini-3.1-flash-lite-image", ids)

    def test_sem_rede_a_lista_cai_na_fixa(self):
        def quebra(self_):
            raise G.ErroGemini("sem rede")

        with mock.patch.object(G.Gemini, "modelos", quebra):
            ids = {m["id"] for m in json.load(self.pedir("/api/modelos"))["modelos"] if m["provedor"] == "gemini"}
        self.assertTrue(set(G.MODELOS_GRATIS) <= ids)

    def test_conversa_longa_avisa_que_mensagens_antigas_ficaram_de_fora(self):
        antigas = [{"role": "user" if i % 2 == 0 else "assistant", "content": "x" * 7000} for i in range(14)]
        corpo = {"mensagens": antigas + [{"role": "user", "content": "e agora?"}], "modelo": "gemini-3.6-flash"}
        usados = []

        def falso(self_, modelo, msgs, opcoes=None):
            usados.append(len(msgs))
            yield "ok"

        with mock.patch.object(G.Gemini, "conversar", falso):
            ev = sse(self.pedir("/api/chat", corpo))
        self.assertTrue(any(e == "aviso" and "Conversa longa" in d["msg"] for e, d in ev))
        self.assertLess(usados[0], 16)


class TestPersistencia(unittest.TestCase):
    def test_chat_modelo_sobrevive_a_reabrir_o_app(self):
        with tempfile.TemporaryDirectory() as t:
            arq = Path(t) / "config.json"
            Config(arq).atualizar({"chat_modelo": "9router/arsenal"})
            self.assertEqual(Config(arq)["chat_modelo"], "9router/arsenal")

    def test_modelo_gemini_so_sem_provedor(self):
        self.assertTrue(servidor._modelo_e_gemini("gemini-3.6-flash"))
        self.assertFalse(servidor._modelo_e_gemini("gemini/gemini-3.6-flash"))
        self.assertFalse(servidor._modelo_e_gemini("9router/arsenal"))
        self.assertFalse(servidor._modelo_e_gemini(""))


if __name__ == "__main__":
    unittest.main()
