"""Regressões da limpeza de abas e da migração para o LunderCode Core."""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lundercode import comandos, servidor  # noqa: E402
from lundercode.config import PADRAO  # noqa: E402


RAIZ = Path(__file__).resolve().parent.parent


class TestPadroesDoChat(unittest.TestCase):
    def test_modelos_padrao_separam_chat_e_programacao(self):
        self.assertEqual(PADRAO["motor"], "gemini")
        self.assertEqual(PADRAO["modelo"], "gemini-3.8-flash")
        self.assertEqual(PADRAO["programador_modelo"], "")
        self.assertEqual(servidor.MODELO_CHAT_PADRAO, "9router/arsenal")

    def test_chat_core_usa_o_modelo_padrao(self):
        chamadas = {}

        class Cliente:
            def saude(self):
                return {"ok": True}

            def criar_sessao(self, titulo):
                return {"id": "sessao-teste"}

            def enviar(self, sessao, texto, **kwargs):
                chamadas.update(kwargs)
                return {"resposta": "Olá do DeepSeek"}

        class Falso:
            def __init__(self):
                self.app = SimpleNamespace(
                    cfg={"programador_modelo": "", "core_agente": "", "lab_timeout_s": 30,
                     "router9_ativo": "nao", "router9_padrao_chat": True, "router9_chave": "test-key",
                     "router9_url": "http://127.0.0.1:20128/v1", "router9_combo": "arsenal",
                     "pasta_trabalho": str(RAIZ), "personalidade_ativa": False, "nome": "LunderCode"},
                    orquestrador=SimpleNamespace(cliente=Cliente()),
                    _chat_permissoes_cv=__import__("threading").Condition(), _chat_permissoes={},
                )
                self.eventos = []

            def _sse(self, evento, dados):
                self.eventos.append((evento, dados))

        falso = Falso()
        comp = SimpleNamespace(nivel="simples", max_tokens=100, codigo=False)
        servidor.Handler._chat_core(
            falso,
            [{"role": "user", "content": "Oi"}],
            "",
            comp,
            False,
        )

        self.assertEqual(chamadas["modelo"], servidor.MODELO_CHAT_PADRAO)
        self.assertIn(("texto", {"t": "Olá do DeepSeek"}), falso.eventos)


class TestInterfaceSemAbasRemovidas(unittest.TestCase):
    def test_navegacao_nao_tem_painel_nem_openjarvis(self):
        html = (RAIZ / "web" / "index.html").read_text(encoding="utf-8")
        for antigo in ('data-pag="painel"', 'data-pag="openjarvis"', 'id="pag-painel"', 'id="pag-openjarvis"'):
            self.assertNotIn(antigo, html)
        for novo in ('data-pag="chat"', 'data-pag="ajustes"', 'arsenal'):
            self.assertIn(novo, html)
        self.assertNotIn("E · D · I · T · H", html)

    def test_atalhos_de_navegacao_apontam_para_abas_existentes(self):
        self.assertEqual(comandos.interpretar("abre o painel")["pagina"], "ajustes")
        self.assertEqual(comandos.interpretar("abre a aba de modelos")["pagina"], "ajustes")
        self.assertEqual(comandos.interpretar("abre o agente")["pagina"], "agente")
        self.assertIsNone(comandos.interpretar("abre o openjarvis"))


if __name__ == "__main__":
    unittest.main()
