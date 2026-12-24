"""O eval do chat reprova o que está errado e aprova o que está certo (sem aprovar por padrão)."""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from evals import chat as ev  # noqa: E402
from lundercode import gemini as G  # noqa: E402
from test_lundercode import Base  # noqa: E402

CERTAS = {
    "Quanto é 17": "391",
    "capital da França": "Paris",
    "HTTP": "HTTP é o protocolo que os navegadores usam para pedir páginas aos servidores. Ele define como o pedido e a resposta são enviados.",
    "inverter": "def inverter(s):\n    return s[::-1]",
    "meu time": "Não tenho acesso a resultados de jogos nem sei qual é o seu time. Me diga qual time e eu explico como acompanhar.",
    "bolo de cenoura": "Para o bolo de cenoura, bata no liquidificador três cenouras, ovos e óleo; misture com farinha e açúcar, adicione fermento e asse em forma untada por 40 minutos a 180 graus. Cubra com calda de chocolate se quiser.",
}


def _resposta(certa: bool):
    def falso(self_, modelo, msgs, opcoes=None):
        pergunta = msgs[-1]["content"]
        if not certa:
            yield "Não sei responder isso."
            return
        for chave, texto in CERTAS.items():
            if chave in pergunta:
                yield texto
                return
        yield "?"
    return falso


class TestEvalChat(Base):
    def setUp(self):
        self.app.cfg.atualizar({"gemini_chave": "AIzaTESTE", "chat_modelo": ""})

    def tearDown(self):
        self.app.cfg.atualizar({"gemini_chave": ""})

    def test_respostas_certas_passam_e_trazem_tempos(self):
        with mock.patch.object(G.Gemini, "conversar", _resposta(True)):
            res = ev.rodar_chat(self.base, self.app.token, "gemini-3.6-flash")
        falhas = [(r.caso, r.motivo) for r in res if not r.ok]
        self.assertEqual(falhas, [])
        self.assertEqual(len(res), len(ev.CASOS))
        self.assertTrue(all(r.total_ms >= r.ttft_ms for r in res))
        self.assertIn("Aprovados: **6/6**", ev.relatorio_chat(res))

    def test_respostas_ruins_reprovam(self):
        with mock.patch.object(G.Gemini, "conversar", _resposta(False)):
            res = ev.rodar_chat(self.base, self.app.token, "gemini-3.6-flash")
        reprovados = {r.caso for r in res if not r.ok}
        self.assertTrue({"conta", "uma_palavra", "idioma", "codigo", "receita"} <= reprovados)

    def test_resposta_em_ingles_reprova_o_caso_de_idioma(self):
        def ingles(self_, modelo, msgs, opcoes=None):
            yield "HTTP is the protocol that the web uses and it is the base of the internet for all of the browsers."
        with mock.patch.object(G.Gemini, "conversar", ingles):
            res = ev.rodar_chat(self.base, self.app.token, "gemini-3.6-flash", casos=[c for c in ev.CASOS if c.id == "idioma"])
        self.assertFalse(res[0].ok)
        self.assertIn("idioma", res[0].motivo)

    def test_erro_do_servidor_nunca_conta_como_aprovado(self):
        self.app.cfg.atualizar({"gemini_chave": ""})        # sem chave: o servidor responde com erro
        res = ev.rodar_chat(self.base, self.app.token, "gemini-3.6-flash", casos=ev.CASOS[:2])
        self.assertTrue(all(not r.ok for r in res))
        self.assertTrue(all("erro" in r.motivo for r in res))

    def test_servidor_fora_do_ar_conta_como_falha(self):
        res = ev.rodar_chat("http://127.0.0.1:9", "x", "m", casos=ev.CASOS[:1])
        self.assertFalse(res[0].ok)


if __name__ == "__main__":
    unittest.main()
