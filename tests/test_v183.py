"""Testes da v1.8.4: escada de modelagem com contagem no código, permissão mostrando o script e visão automática.

Usa o Blender falso dos testes v1.8.1 (confere o encaminhamento, não a modelagem)."""

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lundercode import agente
from lundercode.agente import Trabalho
from test_agente import TmpDir, novo_agente
from test_v181 import FAKE_PY


@unittest.skipIf(os.name == "nt", "o executável falso é um script de shell (Linux/macOS)")
class TestContagemDeTentativas(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        py = self.tmp / "fake_blender.py"
        py.write_text(FAKE_PY, encoding="utf-8")
        self.exe = self.tmp / "blender"
        self.exe.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{py}" "$@"\n', encoding="utf-8")
        os.chmod(self.exe, 0o755)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _agente(self, tmp):
        ag = novo_agente(tmp, [])
        ag.cfg.atualizar({"agente_comandos": True, "blender_caminho": str(self.exe)})
        t = Trabalho("jogo de teste", "modelo3d", Path(tmp) / "projeto")
        t.pasta.mkdir(parents=True, exist_ok=True)
        return ag, t

    def test_tres_tentativas_por_peca_e_a_quarta_e_recusada(self):
        with TmpDir() as tmp:
            ag, t = self._agente(tmp)
            for i in range(1, 4):
                r = ag._blender_modelagem(t, "blender_executar", {"codigo": "pass", "peca": "Bau"})
                self.assertNotIn("ERRO", r)
                self.assertIn(f"{i} de 3", r)
            r4 = ag._blender_modelagem(t, "blender_executar", {"codigo": "pass", "peca": "bau"})
            self.assertTrue(r4.startswith("ERRO"))
            self.assertIn("3 tentativas", r4)

    def test_contagem_e_separada_por_peca(self):
        with TmpDir() as tmp:
            ag, t = self._agente(tmp)
            for _ in range(3):
                ag._blender_modelagem(t, "blender_executar", {"codigo": "pass", "peca": "bau"})
            outra = ag._blender_modelagem(t, "blender_executar", {"codigo": "pass", "peca": "personagem"})
            self.assertNotIn("ERRO", outra)
            self.assertIn("1 de 3", outra)

    def test_peca_sem_nome_e_recusada(self):
        with TmpDir() as tmp:
            ag, t = self._agente(tmp)
            r = ag._blender_modelagem(t, "blender_executar", {"codigo": "pass", "peca": "  "})
            self.assertTrue(r.startswith("ERRO"))


class TestPermissaoMostraScript(unittest.TestCase):
    def test_descricao_do_blender_mostra_o_codigo(self):
        d = agente.Agente._descricao("blender_executar", {"codigo": "bpy.ops.mesh.primitive_cube_add()", "peca": "bau"})
        self.assertIn("bpy.ops.mesh.primitive_cube_add()", d)
        self.assertIn("bau", d)


class TestVisaoAutomatica(unittest.TestCase):
    def test_sem_modelo_com_visao_avisa_claramente(self):
        with TmpDir() as tmp:
            ag = novo_agente(tmp, [])
            ag.cfg.atualizar({"agente_modelo_visao": ""})
            with mock.patch.object(ag.ollama, "modelos", side_effect=agente.ErroOllama("sem ollama")):
                r = ag._descrever("aGVsbG8=")
            self.assertIn("nenhum modelo instalado enxerga imagens", r)

    def test_escolhe_o_primeiro_modelo_com_visao(self):
        with TmpDir() as tmp:
            ag = novo_agente(tmp, [])
            ag.cfg.atualizar({"agente_modelo_visao": ""})
            caps = {"texto": [], "visao": ["vision"]}
            with mock.patch.object(ag.ollama, "modelos", return_value=[{"nome": "texto:1b"}, {"nome": "llava:latest"}]), \
                 mock.patch.object(ag.ollama, "capacidades", side_effect=lambda n: ["completion"] if n == "texto:1b" else ["vision"]), \
                 mock.patch.object(ag.motor, "conversar_ferramentas", return_value={"content": "uma caixa marrom"}) as conv:
                r = ag._descrever("aGVsbG8=")
            self.assertEqual(conv.call_args[0][0], "llava:latest")
            self.assertIn("uma caixa marrom", r)


if __name__ == "__main__":
    unittest.main()
