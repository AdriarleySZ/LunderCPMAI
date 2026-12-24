import tempfile
import unittest
from pathlib import Path
from arquivos import ler_arquivo


class T(unittest.TestCase):
    def test_basico(self):
        d = Path(tempfile.mkdtemp())
        (d / 'a.txt').write_text('oi', encoding='utf-8')
        self.assertEqual(ler_arquivo(d, 'a.txt'), 'oi')
