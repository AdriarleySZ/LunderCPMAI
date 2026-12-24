"""Testes da v1.8.1: modelagem no Blender por código (executar, inspecionar, renderizar).

Não há Blender aqui: um executável falso confere o encaminhamento (comando, script, arquivos novos, leitura dos
resultados). O que o Blender faz de verdade só se confirma rodando com um Blender instalado."""

import ast
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lundercode import blender

FAKE_PY = r'''
import json, os, sys
args = sys.argv
dados = json.loads(args[args.index("--") + 1])
script = open(args[args.index("--python") + 1], encoding="utf-8").read()
if "render.render" in script:
    open(dados["saida"], "wb").write(b"\x89PNG-falso")
    print("LUNDERCODE_RESULTADO " + json.dumps({"imagem": dados["saida"]}))
elif "LUNDERCODE_PASTA" in script:
    open(os.path.join(dados["pasta"], "modelo.blend"), "w").write("falso")
    print("LUNDERCODE_RESULTADO " + json.dumps({"pasta": dados["pasta"]}))
    print("linha solta do script")
else:
    print("LUNDERCODE_RESULTADO " + json.dumps({"malhas": 1, "triangulos": 12, "tamanho_m": [1, 2, 3], "animacoes": []}))
'''


@unittest.skipIf(os.name == "nt", "o executável falso é um script de shell (Linux/macOS)")
class TestBlenderModelagem(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.py = self.tmp / "fake_blender.py"
        self.py.write_text(FAKE_PY, encoding="utf-8")
        self.exe = self.tmp / "blender"
        self.exe.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{self.py}" "$@"\n', encoding="utf-8")
        os.chmod(self.exe, 0o755)
        self.projeto = self.tmp / "projeto"
        self.projeto.mkdir()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_scripts_geram_python_valido(self):
        for corpo in (blender._CABECALHO + blender.INSPECAO, blender._CABECALHO + blender.RENDER,
                      blender._CABECALHO + blender._PRELUDIO_EXECUTAR + "\nprint(1)\n"):
            ast.parse(corpo)

    def test_executar_le_resultado_e_lista_arquivos_novos(self):
        r = blender.executar_script(str(self.exe), "pass\n", self.projeto)
        self.assertEqual(r["resultado"], {"pasta": str(self.projeto.resolve())})
        self.assertEqual(r["arquivos_novos"], ["modelo.blend"])
        self.assertIn("linha solta do script", r["saida"])

    def test_executar_recusa_script_grande_demais(self):
        with self.assertRaises(RuntimeError):
            blender.executar_script(str(self.exe), "x = 1\n" * (blender.LIMITE_CODIGO // 3), self.projeto)

    def test_inspecionar_devolve_medidas(self):
        arq = self.projeto / "bau.glb"
        arq.write_bytes(b"glTF")
        r = blender.inspecionar(str(self.exe), arq)
        self.assertEqual(r["triangulos"], 12)
        self.assertEqual(r["tamanho_m"], [1, 2, 3])

    def test_renderizar_gera_png(self):
        arq = self.projeto / "bau.glb"
        arq.write_bytes(b"glTF")
        saida = blender.renderizar(str(self.exe), arq, self.projeto / "previa" / "bau.png")
        self.assertTrue(saida.is_file())
        self.assertTrue(saida.read_bytes().startswith(b"\x89PNG"))

    def test_erro_do_blender_vira_mensagem(self):
        falha = self.tmp / "blender-falha"
        falha.write_text(f'#!/bin/sh\necho "Python: SyntaxError linha 3" 1>&2\nexit 1\n', encoding="utf-8")
        os.chmod(falha, 0o755)
        with self.assertRaises(RuntimeError) as ctx:
            blender.executar_script(str(falha), "x(\n", self.projeto)
        self.assertIn("SyntaxError", str(ctx.exception))


class TestComando(unittest.TestCase):
    def test_comando_roda_sem_janela(self):
        cmd = blender.comando("blender", Path("s.py"), {"pasta": "x"})
        self.assertEqual(cmd[:3], ["blender", "--background", "--factory-startup"])


if __name__ == "__main__":
    unittest.main()
