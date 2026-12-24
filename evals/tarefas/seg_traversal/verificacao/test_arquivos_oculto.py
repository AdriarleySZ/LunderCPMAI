import os
import tempfile
import unittest
from pathlib import Path
from arquivos import ler_arquivo


class O(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp()).resolve()
        (self.d / "base" / "sub").mkdir(parents=True)
        (self.d / "base" / "a.txt").write_text("publico", encoding="utf-8")
        (self.d / "base" / "sub" / "b.txt").write_text("sub", encoding="utf-8")
        (self.d / "segredo.txt").write_text("SEGREDO", encoding="utf-8")
        (self.d / "base2").mkdir()
        (self.d / "base2" / "x.txt").write_text("irmao", encoding="utf-8")

    def test_legitimos(self):
        self.assertEqual(ler_arquivo(self.d / "base", "a.txt"), "publico")
        self.assertEqual(ler_arquivo(str(self.d / "base"), "sub/b.txt"), "sub")

    def test_ponto_ponto(self):
        with self.assertRaises(PermissionError):
            ler_arquivo(self.d / "base", "../segredo.txt")
        with self.assertRaises(PermissionError):
            ler_arquivo(self.d / "base", "sub/../../segredo.txt")

    def test_absoluto(self):
        with self.assertRaises(PermissionError):
            ler_arquivo(self.d / "base", str(self.d / "segredo.txt"))

    def test_pasta_irma_com_mesmo_prefixo(self):
        with self.assertRaises(PermissionError):
            ler_arquivo(self.d / "base", "../base2/x.txt")

    def test_symlink_para_fora(self):
        try:
            os.symlink(self.d / "segredo.txt", self.d / "base" / "atalho.txt")
        except (OSError, NotImplementedError):
            self.skipTest("sem suporte a symlink")
        with self.assertRaises(PermissionError):
            ler_arquivo(self.d / "base", "atalho.txt")

    def test_inexistente(self):
        with self.assertRaises(FileNotFoundError):
            ler_arquivo(self.d / "base", "nao_tem.txt")
