"""Testes da v1.8.5: Mochi removida e limpeza dos hooks antigos."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lundercode import limpeza  # noqa: E402


class TestLimpezaDaMochi(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.alvo = self.tmp / "settings.json"

    def _gravar(self, dados):
        self.alvo.write_text(json.dumps(dados, ensure_ascii=False), "utf-8")

    def _ler(self):
        return json.loads(self.alvo.read_text("utf-8"))

    def test_tira_so_os_hooks_da_lundercode_e_mantem_os_do_usuario(self):
        self._gravar({
            "theme": "dark",
            "hooks": {
                "Stop": [
                    {"hooks": [{"type": "command", "command": "echo meu"}]},
                    {"hooks": [{"type": "command", "command": '"py" "C:/x/lundercode/hook_claude.py"', "timeout": 10}]},
                ],
                "PermissionRequest": [{"hooks": [{"type": "command", "command": '"C:/x/LunderCodeHook.exe"', "timeout": 120}]}],
            },
        })
        self.assertTrue(limpeza.limpar_hooks(self.alvo))
        dados = self._ler()
        self.assertEqual(dados["theme"], "dark")
        self.assertEqual(dados["hooks"], {"Stop": [{"hooks": [{"type": "command", "command": "echo meu"}]}]})
        self.assertTrue(list(self.tmp.glob("settings.json.lundercode-backup-*")))

    def test_remove_a_chave_hooks_quando_so_havia_hooks_da_lundercode(self):
        self._gravar({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": '"py" "x/hook_claude.py"'}]}]}})
        self.assertTrue(limpeza.limpar_hooks(self.alvo))
        self.assertNotIn("hooks", self._ler())

    def test_repetir_nao_mexe_de_novo(self):
        self._gravar({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "echo meu"}]}]}})
        self.assertFalse(limpeza.limpar_hooks(self.alvo))
        self.assertEqual(len(list(self.tmp.glob("settings.json.lundercode-backup-*"))), 0)

    def test_json_quebrado_fica_como_esta(self):
        self.alvo.write_text("{quebrado", "utf-8")
        self.assertFalse(limpeza.limpar_hooks(self.alvo))
        self.assertEqual(self.alvo.read_text("utf-8"), "{quebrado")

    def test_limpar_nunca_falha_sem_arquivo_nenhum(self):
        with mock.patch.object(limpeza.Path, "home", return_value=self.tmp / "sem-nada"):
            limpeza.limpar()   # não pode levantar exceção

    def test_limpar_apaga_os_arquivos_antigos_da_pasta_de_dados(self):
        (self.tmp / "hook.json").write_text("{}", "utf-8")
        (self.tmp / "LunderCodeHook.exe").write_text("x", "utf-8")
        with mock.patch("lundercode.config.pasta_dados", return_value=self.tmp), \
             mock.patch.object(limpeza.Path, "home", return_value=self.tmp / "sem-nada"):
            limpeza.limpar()
        self.assertFalse((self.tmp / "hook.json").exists())
        self.assertFalse((self.tmp / "LunderCodeHook.exe").exists())


if __name__ == "__main__":
    unittest.main()
