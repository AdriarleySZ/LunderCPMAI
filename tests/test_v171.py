"""Testes de comandos, complexidade do pedido e remoção dos motores locais antigos (sem rede)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lundercode import comandos, complexidade, sistema
from lundercode.config import PADRAO


class TestMotoresAntigosRemovidos(unittest.TestCase):
    def test_modulos_antigos_nao_existem(self):
        raiz = Path(__file__).resolve().parents[1] / "lundercode"
        for nome in ("ollama.py", "openjarvis.py"):
            self.assertFalse((raiz / nome).exists(), nome)

    def test_configuracao_nao_tem_mais_chaves_dos_motores_antigos(self):
        for chave in ("ollama_host", "openjarvis_host", "ia_threads", "ia_prioridade_baixa", "contexto"):
            self.assertNotIn(chave, PADRAO)
        self.assertEqual(PADRAO["motor"], "gemini")

    def test_comandos_antigos_viram_conversa_comum(self):
        for frase in ("LunderCode, instala o OpenJarvis", "abre o openjarvis"):
            r = comandos.interpretar(frase)
            self.assertFalse(r and str(r.get("acao", "")).endswith("jarvis"), frase)

    def test_sistema_nao_mede_processos_de_motor_local(self):
        self.assertFalse(hasattr(sistema, "baixar_prioridade_ollama"))
        self.assertNotIn("ollama", sistema.ler_detalhado())


class TestComandos(unittest.TestCase):
    def test_brain_tem_navegacao_no_chat(self):
        self.assertEqual(comandos.interpretar("LunderCode, abre o Brain")["pagina"], "brain")
        self.assertEqual(comandos.interpretar("mostra as memórias")["pagina"], "brain")


class TestComplexidade(unittest.TestCase):
    def test_pedido_simples_e_pedido_de_codigo(self):
        simples = complexidade.analisar("oi")
        codigo = complexidade.analisar("crie uma API em python com testes e explique passo a passo")
        self.assertLess(simples.max_tokens, codigo.max_tokens)
        self.assertTrue(codigo.codigo)

    def test_modo_codigo_sobe_o_nivel(self):
        c = complexidade.analisar("oi", modo_codigo=True)
        self.assertEqual(c.nivel, "complexa")
        self.assertGreaterEqual(c.max_tokens, 4096)


if __name__ == "__main__":
    unittest.main()
