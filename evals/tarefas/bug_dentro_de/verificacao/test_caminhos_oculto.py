import os
import tempfile
import unittest
from pathlib import Path
from caminhos import dentro_de


class O(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp()).resolve()
        (self.d / "proj").mkdir()
        (self.d / "proj2").mkdir()
        (self.d / "proj" / "sub").mkdir()

    def test_irmao_com_prefixo_igual(self):
        self.assertFalse(dentro_de(self.d / "proj", self.d / "proj2"))
        self.assertFalse(dentro_de(str(self.d / "proj"), str(self.d / "proj2" / "x")))

    def test_dentro_e_a_propria_base(self):
        self.assertTrue(dentro_de(self.d / "proj", self.d / "proj" / "sub" / "a.txt"))
        self.assertTrue(dentro_de(self.d / "proj", self.d / "proj"))

    def test_ponto_ponto(self):
        self.assertFalse(dentro_de(self.d / "proj", self.d / "proj" / "sub" / ".." / ".." / "proj2"))
        self.assertTrue(dentro_de(self.d / "proj", self.d / "proj" / "sub" / ".." / "x"))

    def test_relativo_e_relativo_a_base(self):
        self.assertTrue(dentro_de(self.d / "proj", "sub/a.txt"))
        self.assertFalse(dentro_de(self.d / "proj", "../proj2"))

    def test_symlink_para_fora(self):
        try:
            os.symlink(self.d / "proj2", self.d / "proj" / "atalho")
        except (OSError, NotImplementedError):
            self.skipTest("sem suporte a symlink")
        self.assertFalse(dentro_de(self.d / "proj", self.d / "proj" / "atalho" / "x"))
