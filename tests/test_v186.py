"""Testes da v1.8.6: memória de modelagem (diário de erros, receitas verificadas, regras e votos)."""

import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lundercode.agente import Trabalho
from lundercode.aprendizado import Aprendizado, chave_erro
from test_agente import TmpDir, novo_agente

FAKE = r'''
import json, os, sys
args = sys.argv
dados = json.loads(args[args.index("--") + 1])
script = open(args[args.index("--python") + 1], encoding="utf-8").read()
if "FALHAR" in script:
    sys.stderr.write("Traceback (most recent call last):\n  File \"/tmp/x.py\", line 7\nAttributeError: 'Object' has no attribute 'foo'\n")
    sys.exit(1)
if "render.render" in script:
    open(dados["saida"], "wb").write(b"\x89PNG")
    print("LUNDERCODE_RESULTADO " + json.dumps({"imagem": dados["saida"]}))
elif "LUNDERCODE_PASTA" in script:
    open(os.path.join(dados["pasta"], "bau.blend"), "w").write("x")
    print("LUNDERCODE_RESULTADO " + json.dumps({"pasta": dados["pasta"]}))
else:
    print("LUNDERCODE_RESULTADO " + json.dumps({"malhas": 1, "triangulos": 12, "tamanho_m": [1, 1, 1], "animacoes": []}))
'''


class TestMemoria(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.apr = Aprendizado(self.tmp / "a.db")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_mesmo_erro_com_numeros_e_caminhos_diferentes_tem_a_mesma_chave(self):
        a = chave_erro("Traceback\n  File \"/a/b.py\", line 3\nAttributeError: obj 7 sem foo")
        b = chave_erro("Traceback\n  File \"C:\\x\\y.py\", line 99\nAttributeError: obj 12 sem foo")
        self.assertEqual(a, b)

    def test_erro_repetido_conta_vezes_e_guarda_o_conserto(self):
        self.apr.registrar_erro("blender", "bau", "ValueError: x 1")
        info = self.apr.registrar_erro("blender", "bau", "ValueError: x 2")
        self.assertEqual(info["vezes"], 2)
        rid = self.apr.registrar_receita("blender", "bau", "caixa", "pass", "bau.glb")
        self.apr.ligar_erros([info["chave"]], rid)
        self.assertEqual(self.apr.conserto_conhecido("blender", "ValueError: x 3")["receita_conserto"], rid)
        self.assertIn(f"#{rid}", self.apr.regras("blender")[0])

    def test_receita_so_e_sugerida_depois_de_verificada(self):
        self.apr.registrar_receita("blender", "espada", "lamina", "pass", "espada.glb")
        self.assertEqual(self.apr.buscar("blender", "espada"), [])
        self.assertIsNotNone(self.apr.verificar_arquivo("espada.glb"))
        self.assertEqual(self.apr.buscar("blender", "espada")[0]["peca"], "espada")

    def test_busca_prefere_a_peca_parecida(self):
        for peca, arq in (("bau", "b.glb"), ("espada", "e.glb")):
            self.apr.registrar_receita("blender", peca, peca, "pass", arq)
            self.apr.verificar_arquivo(arq)
        self.assertEqual(self.apr.buscar("blender", "espada longa")[0]["peca"], "espada")
        self.assertEqual(len(self.apr.buscar("blender", "dragao")), 0)

    def test_votos_ruins_tiram_a_receita_das_sugestoes(self):
        rid = self.apr.registrar_receita("blender", "bau", "bau", "pass", "b.glb")
        self.apr.verificar_arquivo("b.glb")
        self.apr.votar(rid, False)
        self.assertEqual(len(self.apr.buscar("blender", "bau")), 1)   # nota -1 ainda aparece
        self.apr.votar(rid, False)
        self.assertEqual(self.apr.buscar("blender", "bau"), [])       # nota -2 sai
        self.apr.votar(rid, True)
        self.apr.votar(rid, True)
        self.assertEqual(len(self.apr.buscar("blender", "bau")), 1)

    def test_resumo(self):
        self.apr.registrar_erro("blender", "bau", "ValueError: x")
        r = self.apr.resumo("blender")
        self.assertEqual((r["erros_vistos"], r["receitas"]), (1, 0))


@unittest.skipIf(os.name == "nt", "o executável falso é um script de shell")
class TestFluxoNoAgente(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        py = self.tmp / "fake.py"
        py.write_text(FAKE, encoding="utf-8")
        self.exe = self.tmp / "blender"
        self.exe.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{py}" "$@"\n', encoding="utf-8")
        os.chmod(self.exe, 0o755)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_erro_conserto_inspecao_voto(self):
        with TmpDir() as tmp:
            ag = novo_agente(tmp, [])
            ag.cfg.atualizar({"agente_comandos": True, "blender_caminho": str(self.exe)})
            t = Trabalho("jogo", "modelo3d", Path(tmp) / "projeto")
            t.pasta.mkdir(parents=True, exist_ok=True)
            erro = ag._blender_modelagem(t, "blender_executar", {"codigo": "FALHAR", "peca": "bau"})
            self.assertTrue(erro.startswith("ERRO"))
            ok = json.loads(ag._blender_modelagem(t, "blender_executar", {"codigo": "# caixa de bau\npass", "peca": "bau"}))
            rid = ok["receita"]
            self.assertTrue(any(e["tipo"] == "receita" and e["dados"]["receita"] == rid for e in t.eventos))
            # o erro anterior agora aponta para a receita que resolveu
            erro2 = ag._blender_modelagem(t, "blender_executar", {"codigo": "FALHAR", "peca": "bau2"})
            self.assertIn(f"receita #{rid}", erro2)
            # ainda não verificada: não é sugerida; depois da inspeção, é
            self.assertEqual(json.loads(ag._blender_receitas({"busca": "bau"}))["receitas"], [])
            medidas = json.loads(ag._blender_modelagem(t, "blender_inspecionar", {"arquivo": "bau.blend"}))
            self.assertNotIn("receita_verificada", medidas)   # só a inspeção não basta: falta a prévia
            self.assertEqual(json.loads(ag._blender_receitas({"busca": "bau"}))["receitas"], [])
            with mock.patch.object(ag, "_descrever", return_value="uma caixa"):
                texto = ag._blender_modelagem(t, "blender_renderizar", {"arquivo": "bau.blend"})
            self.assertIn(f"Receita #{rid} aprovada", texto)
            achadas = json.loads(ag._blender_receitas({"busca": "bau"}))["receitas"]
            self.assertEqual(achadas[0]["id"], rid)
            self.assertIn("caixa de bau", ag._blender_receitas({"id": rid}))
            ag.aprendizado.votar(rid, False)
            ag.aprendizado.votar(rid, False)
            self.assertEqual(json.loads(ag._blender_receitas({"busca": "bau"}))["receitas"], [])


if __name__ == "__main__":
    unittest.main()
