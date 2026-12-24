"""Testes do esquadrão de terminais, sem abrir o OpenCode de verdade.

O terminal é substituído por um dublê que devolve o marcador de fim; a verificação final também é
falsa. O que fica testado é o fluxo real da LunderCode: criação dos terminais, comando, espera,
integração, tratamento de código de saída e ausência de "sucesso" quando algo falha.
"""

import json
import re
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lundercode.esquadrao import MAX_TAREFAS, SENTINELA_PREFIXO, Esquadrao


class SessaoFalsa:
    def __init__(self, comando: str, codigo: int = 0):
        self.comando = comando
        self.id = f"f{abs(hash(comando)) % 100000:05d}"
        self.titulo = ""
        achado = re.search(r"Write-Output \('__LUNDERCODE_FIM_' \+ '([0-9a-f]+)__ '", comando)
        self.token = SENTINELA_PREFIXO + (achado.group(1) if achado else "semtoken") + "__"
        self._partes = [b"saida do terminal\n", (self.token + f" {codigo}\n").encode()]
        self.fechada = False

    def ler(self, pos: int, timeout: float = 0):
        time.sleep(0.01)
        if pos < len(self._partes):
            dados = self._partes[pos]
            return dados, pos + 1, True
        return b"", pos, not self.fechada

    def fechar(self):
        self.fechada = True


class TerminaisFalsos:
    def __init__(self, codigo_primeiro: int = 0):
        self.sessoes = []
        self.codigo_primeiro = codigo_primeiro

    def criar(self, tipo, comando, cwd, cols=120, rows=32):
        codigo = self.codigo_primeiro if "Trabalhador 1" in comando else 0
        s = SessaoFalsa(comando, codigo)
        self.sessoes.append(s)
        return s

    def fechar(self, terminal_id):
        for s in self.sessoes:
            if s.id == terminal_id:
                s.fechar()


class TerminaisTentativas(TerminaisFalsos):
    """Cada tentativa grava um resultado diferente na própria cópia isolada."""

    def criar(self, tipo, comando, cwd, cols=120, rows=32):
        s = super().criar(tipo, comando, cwd, cols, rows)
        # A cópia isolada termina em "a<N>"; usar o caminho evita depender do texto do comando,
        # que não numera a tentativa 1.
        achado = re.search(r"[\\/]a(\d+)[\\/]?$", str(cwd))
        if achado and "Trabalhador" in comando:
            (Path(cwd) / "resultado.txt").write_text("tentativa " + achado.group(1), encoding="utf-8")
        return s


class LaboratorioFalso:
    def __init__(self):
        self.chamadas = []

    def executar_testes(self, comando):
        self.chamadas.append(comando)
        return {"ok": True, "executado": True, "comando": comando or "detectado",
                "log": "3 testes passaram", "total": 3, "falhas": 0}

    def _log(self, *a, **k):
        pass


class ConfigFalsa(dict):
    def get(self, chave, padrao=None):
        return super().get(chave, padrao)


class TestEsquadrao(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.pasta = Path(self.tmp.name)
        self.cfg = ConfigFalsa(opencode_modelo="", lab_timeout_s=10, lab_comando_testes="",
                               opencode_senha="")
        self.terminais = TerminaisFalsos()
        self.lab = LaboratorioFalso()
        self.esq = Esquadrao(self.cfg, self.terminais, self.lab)
        self.which = patch("lundercode.esquadrao.shutil.which", return_value=r"C:\fake\opencode.cmd")
        self.which.start()

    def tearDown(self):
        self.which.stop()
        self.tmp.cleanup()

    def _esperar(self, segundos=5):
        fim = time.time() + segundos
        while time.time() < fim:
            if self.esq.trabalho and self.esq.trabalho.thread:
                self.esq.trabalho.thread.join(timeout=0.1)
                if not self.esq.trabalho.thread.is_alive():
                    return
            time.sleep(0.02)
        self.fail("o esquadrão não terminou no prazo")

    def test_fluxo_completo_cria_terminais_e_verifica(self):
        r = self.esq.iniciar("Corrigir dois arquivos e validar",
                             ["tarefa um", "tarefa dois"], pasta=self.pasta,
                             comando_final="python -m unittest")
        self.assertEqual(r["total"], 2)
        self.assertIn(r["estado"], ("preparando", "executando"))
        self._esperar()
        t = self.esq.trabalho
        self.assertEqual(t.estado, "concluido")
        self.assertEqual([x.estado for x in t.tarefas], ["concluido", "concluido"])
        self.assertEqual(len(self.terminais.sessoes), 3)  # 2 trabalhadores + integrador
        self.assertEqual(self.lab.chamadas, ["python -m unittest"])
        self.assertIsNotNone(t.teste)
        self.assertTrue(t.teste["ok"])
        self.assertIn("saida do terminal", t.tarefas[0].log)
        self.assertIn(SENTINELA_PREFIXO, t.tarefas[0].log)
        self.assertTrue(t.tarefas[0].prompt.exists())
        self.assertIn("TRABALHADOR 1", t.tarefas[0].prompt.read_text(encoding="utf-8"))

    def test_tres_tentativas_isoladas_aplicam_uma_vencedora(self):
        self.esq.terminais = TerminaisTentativas()
        r = self.esq.iniciar("Testar três tentativas isoladas", ["criar resultado"],
                             pasta=self.pasta, comando_final="python -m unittest", tentativas=3)
        self.assertEqual(r["tentativas"], 3)
        self.assertEqual(r["total"], 3)
        self._esperar()
        t = self.esq.trabalho
        self.assertEqual(t.estado, "concluido")
        self.assertEqual(len(self.esq.terminais.sessoes), 4)  # 3 tentativas + integrador
        self.assertEqual(len({str(x.pasta) for x in t.tarefas}), 3)
        vencedoras = [x for x in t.tarefas if x.vencedor]
        self.assertEqual(len(vencedoras), 1)
        self.assertEqual((self.pasta / "resultado.txt").read_text(encoding="utf-8"),
                         "tentativa " + str(vencedoras[0].tentativa))
        self.assertTrue((vencedoras[0].pasta / "resultado.txt").is_file())

    def test_falha_de_um_trabalhador_nao_vira_sucesso(self):
        self.esq.terminais = TerminaisFalsos(codigo_primeiro=2)
        self.esq.iniciar("Tarefa com falha real", ["vai falhar", "vai passar"], pasta=self.pasta)
        self._esperar()
        t = self.esq.trabalho
        self.assertEqual(t.estado, "revisar")
        self.assertEqual(t.tarefas[0].estado, "falhou")
        self.assertEqual(t.tarefas[0].codigo, 2)
        self.assertIn("sem sucesso", t.erro)

    def test_pacote_final_cria_zip_e_ignora_metadados(self):
        (self.pasta / "README.md").write_text("conteudo real\n", encoding="utf-8")
        (self.pasta / ".env").write_text("SEGREDO=nao-pode-vazar\n", encoding="utf-8")
        self.esq.iniciar("Gerar pacote final do projeto", ["tarefa"], pasta=self.pasta)
        self._esperar()
        r = self.esq.empacotar()
        self.assertTrue(r["ok"])
        self.assertEqual(r["arquivos"], 1)
        self.assertEqual(len(r["sha256"]), 64)
        pacote = Path(r["caminho"])
        self.assertTrue(pacote.is_file())
        with zipfile.ZipFile(pacote) as z:
            nomes = z.namelist()
            relatorio = z.read("_entrega/RELATORIO.md").decode("utf-8")
            dados = json.loads(z.read("_entrega/RELATORIO.json").decode("utf-8"))
        self.assertIn("README.md", nomes)
        self.assertIn("_entrega/RELATORIO.md", nomes)
        self.assertIn("_entrega/RELATORIO.json", nomes)
        self.assertTrue(any(n.startswith("_entrega/logs/") for n in nomes))
        self.assertNotIn(".env", nomes)
        self.assertFalse(any(n.startswith(".lundercode/") for n in nomes))
        self.assertIn("Gerar pacote final do projeto", relatorio)
        self.assertEqual(dados["objetivo"], "Gerar pacote final do projeto")
        self.assertEqual(dados["entrega"]["arquivos"], 1)

    def test_pasta_de_entrega_copia_projeto_com_relatorio_e_logs(self):
        (self.pasta / "README.md").write_text("conteudo real\n", encoding="utf-8")
        (self.pasta / ".env").write_text("SEGREDO=nao-pode-vazar\n", encoding="utf-8")
        (self.pasta / ".git").mkdir()
        (self.pasta / ".git" / "config").write_text("[core]\n", encoding="utf-8")
        (self.pasta / "node_modules").mkdir()
        (self.pasta / "node_modules" / "x.js").write_text("x", encoding="utf-8")
        (self.pasta / "_entrega").mkdir()
        (self.pasta / "_entrega" / "antigo.txt").write_text("velho", encoding="utf-8")
        self.esq.iniciar("Entregar o projeto em pasta", ["tarefa"], pasta=self.pasta)
        self._esperar()

        r = self.esq.empacotar("pasta")
        self.assertTrue(r["ok"])
        self.assertEqual(r["formato"], "pasta")
        self.assertEqual(r["arquivos"], 1)
        self.assertGreaterEqual(r["extras"], 3)
        destino = Path(r["caminho"])
        self.assertTrue(destino.is_dir())
        self.assertTrue((destino / "README.md").is_file())
        self.assertFalse((destino / ".env").exists())
        self.assertFalse((destino / ".git").exists())
        self.assertFalse((destino / "node_modules").exists())
        self.assertFalse((destino / "_entrega" / "antigo.txt").exists())
        relatorio = destino / "_entrega" / "RELATORIO.md"
        self.assertTrue(relatorio.is_file())
        self.assertIn("Entregar o projeto em pasta", relatorio.read_text(encoding="utf-8"))
        dados = json.loads((destino / "_entrega" / "RELATORIO.json").read_text(encoding="utf-8"))
        self.assertEqual(dados["entrega"]["arquivos"], 1)
        self.assertTrue(dados["entrega"]["logs"])
        self.assertTrue(any((destino / "_entrega" / "logs").glob("*.log")))

    def test_formato_de_entrega_invalido(self):
        self.esq.iniciar("Objetivo válido", ["tarefa"], pasta=self.pasta)
        self._esperar()
        with self.assertRaisesRegex(ValueError, "formato"):
            self.esq.empacotar("tar")

    def test_sem_opencode_recusa(self):
        with patch("lundercode.esquadrao.shutil.which", return_value=None):
            with self.assertRaisesRegex(ValueError, "OpenCode"):
                self.esq.iniciar("Objetivo válido", ["tarefa"], pasta=self.pasta)

    def test_limite_de_tarefas(self):
        with self.assertRaisesRegex(ValueError, "no máximo"):
            self.esq.iniciar("Objetivo válido", [f"t{i}" for i in range(MAX_TAREFAS + 1)],
                             pasta=self.pasta)

    def test_parar_fecha_terminais(self):
        # Sessão que nunca termina: o teste confere o cancelamento explícito.
        class SessaoLenta(SessaoFalsa):
            def ler(self, pos, timeout=0):
                time.sleep(0.02)
                return b"", pos, True

        class TerminaisLentos(TerminaisFalsos):
            def criar(self, *a, **k):
                s = SessaoLenta(k.get("comando", ""))
                self.sessoes.append(s)
                return s

        self.esq.terminais = TerminaisLentos()
        self.esq.iniciar("Cancelar terminais", ["tarefa longa"], pasta=self.pasta)
        for _ in range(100):
            if self.esq.trabalho.tarefas[0].terminal_id:
                break
            time.sleep(0.02)
        self.assertTrue(self.esq.parar())
        self.assertEqual(self.esq.trabalho.estado, "cancelado")
        self.assertTrue(self.esq.terminais.sessoes[0].fechada)


if __name__ == "__main__":
    unittest.main()
