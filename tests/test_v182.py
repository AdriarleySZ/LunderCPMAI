"""Testes da v1.8.2: a LunderCode modela primeiro (Blender) em vez de depender de modelos prontos; sem Tripo no caminho principal."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lundercode import agente


class TestEscadaDeModelagem(unittest.TestCase):
    def test_receita_usa_blender_e_nao_depende_de_servico_externo(self):
        texto = agente.RECEITAS["modelo3d"]
        self.assertIsInstance(texto, str)
        self.assertIn("blender_executar", texto)
        self.assertIn("blender_inspecionar", texto)
        self.assertNotIn("roblox_buscar_assets", texto)

    def test_tripo_nao_e_o_caminho_principal(self):
        for chave in ("modelo3d", "mod_jogo", "animacao_web", "geral"):
            texto = agente.RECEITAS[chave]
            with self.subTest(receita=chave):
                self.assertNotIn("tripo_gerar -> ", texto)
                self.assertNotIn("Use tripo_gerar", texto)

    def test_ferramentas_de_modelagem_existem_no_catalogo_quando_comandos_ligados(self):
        import inspect
        fonte = inspect.getsource(agente.Agente._catalogo)
        for nome in ("blender_executar", "blender_inspecionar", "blender_renderizar"):
            self.assertIn(nome, fonte)


class TestTripoDesligada(unittest.TestCase):
    def test_padrao_e_desligada(self):
        from lundercode.config import PADRAO
        self.assertIs(PADRAO["tripo_usar"], False)

    def test_filtro_remove_tripo_do_catalogo(self):
        import inspect
        fonte = inspect.getsource(agente.Agente._catalogo)
        self.assertIn('startswith("tripo_")', fonte)


if __name__ == "__main__":
    unittest.main()
