"""O antigo modo Chamada não existe mais; o que é de outros recursos (voz, tradutor, «ei LunderCode») continua."""

import json
import re
import sys
import unittest
import urllib.error
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from lundercode.config import PADRAO  # noqa: E402
from test_lundercode import Base  # noqa: E402


class TestSemChamada(Base):
    def test_arquivos_exclusivos_foram_removidos(self):
        for rel in ("lundercode/chamada.py", "web/chamada.js", "web/chamada.css", "tests/test_chamada.py"):
            self.assertFalse((RAIZ / rel).exists(), rel)

    def test_nenhum_arquivo_da_interface_menciona_a_pagina_ou_a_api(self):
        proibido = re.compile(r"pag-chamada|data-pag=.chamada|/api/chamada|chamada\.(?:js|css)|ir\('chamada'\)")
        achados = []
        arquivos = list((RAIZ / "web").glob("*.js")) + list((RAIZ / "web").glob("*.css")) + [RAIZ / "web/index.html"]
        for p in arquivos:
            for i, linha in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
                if proibido.search(linha):
                    achados.append(f"{p.name}:{i}")
        self.assertEqual(achados, [])

    def test_classes_ch_da_interface_antiga_nao_existem(self):
        for nome in ("app.bundle.css", "tradutor.css"):
            self.assertNotRegex((RAIZ / "web" / nome).read_text(encoding="utf-8"), r"\.ch-[a-z]")

    def test_rotas_da_chamada_nao_existem(self):
        for rota in ("/api/chamada/diagnostico", "/api/chamada/traduzir"):
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                self.pedir(rota, {} if "traduzir" in rota else None)
            self.assertEqual(ctx.exception.code, 404, rota)

    def test_config_sem_chaves_da_chamada(self):
        self.assertEqual([k for k in PADRAO if k.startswith("chamada_")], [])
        self.assertNotIn("chamada_origem", json.load(self.pedir("/api/config")))

    def test_o_que_nao_e_da_chamada_continua(self):
        # «ei LunderCode» (chamar o assistente pelo nome) é recurso de voz, não o modo Chamada.
        self.assertIn("function chamada(", (RAIZ / "web/util.js").read_text(encoding="utf-8"))
        # Tradutor, ElevenLabs e TTS continuam presentes.
        self.assertTrue((RAIZ / "web/tradutor.js").exists())
        self.assertTrue((RAIZ / "lundercode/elevenlabs.py").exists())
        self.assertTrue((RAIZ / "lundercode/voz.py").exists())
        with self.assertRaises(urllib.error.HTTPError) as ctx:   # /api/tts existe (400 = sem texto, não 404 de rota)
            self.pedir("/api/tts", {"texto": ""})
        self.assertEqual(ctx.exception.code, 400)


if __name__ == "__main__":
    unittest.main()
