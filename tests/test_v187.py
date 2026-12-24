"""Testes da v1.8.7: memória para código e animação, lições, trava de segurança do Blender, API da memória."""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lundercode import blender
from lundercode.agente import Trabalho
from lundercode.aprendizado import Aprendizado, chave_erro, dominio_do_codigo
from test_agente import TmpDir, novo_agente


class TestDominiosEChaves(unittest.TestCase):
    def test_dominio_do_codigo(self):
        self.assertEqual(dominio_do_codigo("bpy.ops.mesh.primitive_cube_add()"), "blender")
        self.assertEqual(dominio_do_codigo("obj.keyframe_insert('location', frame=1)"), "animacao")
        self.assertEqual(dominio_do_codigo("arm = bpy.data.armatures.new('x')"), "animacao")

    def test_chave_do_compilador_usa_a_linha_do_erro_e_nao_a_ultima(self):
        a = chave_erro("> Task :compileJava\nFoo.java:12: error: cannot find symbol\nBUILD FAILED in 3s")
        b = chave_erro("> Task :compileJava\nBar.java:99: error: ';' expected\nBUILD FAILED in 8s")
        self.assertNotEqual(a, b)
        self.assertIn("cannot find symbol", a)

    def test_chave_do_luau_ignora_o_trecho_do_codigo(self):
        a = chave_erro('ERRO: [string "local x = 1"]:12: attempt to index nil with \'Parent\'')
        b = chave_erro('ERRO: [string "local y = 2"]:40: attempt to index nil with \'Parent\'')
        self.assertEqual(a, b)


class TestMemoria(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.apr = Aprendizado(self.tmp / "a.db")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_receita_de_animacao_so_e_aprovada_com_animacao(self):
        self.apr.registrar_receita("animacao", "personagem", "anda", "keyframe_insert", "p.glb")
        self.assertIsNone(self.apr.verificar_arquivo("p.glb", com_animacao=False))
        self.assertIsNotNone(self.apr.verificar_arquivo("p.glb", com_animacao=True))

    def test_licoes_entram_no_prompt_e_nao_duplicam(self):
        self.apr.anotar_licao("blender", "No Blender 4 use bmesh.")
        self.apr.anotar_licao("blender", "No Blender 4 use bmesh.")
        self.assertEqual(len(self.apr.licoes("blender")), 1)
        self.assertIn("No Blender 4 use bmesh.", self.apr.para_o_prompt(("blender", "codigo")))
        self.assertEqual(Aprendizado(self.tmp / "vazio.db").para_o_prompt(("blender",)), "")

    def test_erro_com_conserto_aparece_no_prompt_mesmo_na_primeira_vez(self):
        info = self.apr.registrar_erro("codigo", "luau", "ERRO: attempt to index nil")
        rid = self.apr.registrar_receita("codigo", "luau", "x", "local ok = true", "", verificada=True)
        self.apr.ligar_erros([info["chave"]], rid)
        self.assertIn("attempt to index nil", self.apr.para_o_prompt(("codigo",)))

    def test_apagar_receita_solta_o_erro_ligado(self):
        info = self.apr.registrar_erro("blender", "bau", "ValueError: x")
        rid = self.apr.registrar_receita("blender", "bau", "bau", "pass")
        self.apr.ligar_erros([info["chave"]], rid)
        self.assertTrue(self.apr.apagar("receita", rid))
        self.assertIsNone(self.apr.registrar_erro("blender", "bau", "ValueError: x")["receita"])
        self.assertFalse(self.apr.apagar("receita", 999))

    def test_listar_tem_receitas_erros_e_licoes(self):
        self.apr.registrar_erro("blender", "bau", "ValueError: x")
        self.apr.anotar_licao("codigo", "use pcall")
        r = self.apr.listar()
        self.assertEqual((len(r["erros"]), len(r["licoes"]), len(r["receitas"])), (1, 1, 0))


class TestCodigoNoAgente(unittest.TestCase):
    def test_erro_de_codigo_se_repete_e_o_conserto_volta_junto(self):
        with TmpDir() as tmp:
            ag = novo_agente(tmp, [])
            t = Trabalho("jogo", "geral", Path(tmp) / "p")
            nome = "mcp__Servidor_Teste__execute"
            r1 = ag._aprender_codigo(t, nome, {"code": "x.Parent = nil"}, 'ERRO: [string "x"]:3: attempt to index nil with \'Parent\'')
            self.assertIn("ERRO", r1)
            self.assertNotIn("JÁ ACONTECEU", r1)
            # o mesmo passo funciona depois: vira receita (conserto)
            ok = ag._aprender_codigo(t, nome, {"code": "if x then x.Parent = nil end"}, "ok")
            self.assertEqual(ok, "ok")
            self.assertTrue(any(e["tipo"] == "receita" for e in t.eventos))
            # de novo o mesmo erro, em outro trabalho: o código que resolveu vem na resposta
            t2 = Trabalho("jogo2", "geral", Path(tmp) / "p2")
            r2 = ag._aprender_codigo(t2, nome, {"code": "y.Parent = nil"}, 'ERRO: [string "y"]:9: attempt to index nil with \'Parent\'')
            self.assertIn("JÁ ACONTECEU ANTES", r2)
            self.assertIn("if x then x.Parent = nil end", r2)

    def test_comando_com_saida_nao_zero_conta_como_erro_e_zero_nao(self):
        with TmpDir() as tmp:
            ag = novo_agente(tmp, [])
            t = Trabalho("mod", "geral", Path(tmp) / "p")
            r = ag._aprender_codigo(t, "comando", {"programa": "gradlew", "args": ["build"]}, "código de saída 1\nFoo.java:1: error: cannot find symbol")
            self.assertEqual(ag.aprendizado.resumo("codigo")["erros_vistos"], 1)
            self.assertEqual(ag._aprender_codigo(t, "comando", {"programa": "git", "args": ["status"]}, "código de saída 0\nok"), "código de saída 0\nok")
            self.assertEqual(ag.aprendizado.resumo("codigo")["erros_vistos"], 1)

    def test_ferramentas_que_nao_sao_de_codigo_passam_direto(self):
        with TmpDir() as tmp:
            ag = novo_agente(tmp, [])
            t = Trabalho("x", "geral", Path(tmp) / "p")
            self.assertEqual(ag._aprender_codigo(t, "anotar", {}, "ERRO: qualquer"), "ERRO: qualquer")
            self.assertEqual(ag.aprendizado.resumo()["erros_vistos"], 0)

    def test_licao_e_prompt_do_trabalho(self):
        with TmpDir() as tmp:
            ag = novo_agente(tmp, [])
            t = Trabalho("x", "geral", Path(tmp) / "p")
            self.assertEqual(ag._executar_base(t, "aprender_licao", {"licao": "Sempre teste o código antes.", "dominio": "codigo"}, {}), "Lição guardada.")
            texto = ag._memoria_texto()
            self.assertIn("Sempre teste o código antes.", texto)
            self.assertIn("aprender_licao", texto)


class TestTravaDoBlender(unittest.TestCase):
    def test_recusa_codigo_perigoso(self):
        for c in ("import subprocess", "import os\nos.system('x')", "from urllib import request", "eval('1+1')",
                  "open('/etc/passwd')", "open('C:\\\\Windows\\\\x')", "__import__('socket')", "import shutil"):
            self.assertIsNotNone(blender.verificar_codigo(c), c)

    def test_aceita_codigo_normal_de_modelagem(self):
        ok = "import bpy, bmesh, math\nimport os\nbpy.ops.mesh.primitive_cube_add()\nbpy.ops.wm.save_as_mainfile(filepath=os.path.join(LUNDERCODE_PASTA, 'a.blend'))"
        self.assertIsNone(blender.verificar_codigo(ok))

    def test_executar_script_recusa_antes_de_rodar(self):
        with self.assertRaises(RuntimeError) as c:
            blender.executar_script("/nao/existe/blender", "import subprocess", Path(tempfile.mkdtemp()))
        self.assertIn("script recusado", str(c.exception))


if __name__ == "__main__":
    unittest.main()
