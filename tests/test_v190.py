import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from lundercode import comandos, janelas as J, seguranca  # noqa: E402
from test_lundercode import Base  # noqa: E402


class TestComandosJanela(unittest.TestCase):
    def _ok(self, texto, acao, **extra):
        r = comandos.interpretar(texto)
        self.assertIsNotNone(r, texto)
        self.assertEqual(r["acao"], acao, texto)
        for k, v in extra.items():
            self.assertEqual(r[k], v, texto)

    def test_operacoes(self):
        self._ok("LunderCode, minimiza o spotify", "janela", operacao="minimizar", alvo="spotify")
        self._ok("fecha o chrome por favor", "janela", operacao="fechar", alvo="chrome")
        self._ok("encerra o discord", "janela", operacao="encerrar", alvo="discord")
        self._ok("maximiza o firefox", "janela", operacao="maximizar", alvo="firefox")
        self._ok("traz o vscode para frente", "janela", operacao="focar", alvo="vscode")
        self._ok("LunderCode pode fechar o google chrome", "janela", operacao="fechar", alvo="google chrome")
        self._ok("abre o bloco de notas", "abrir_app", alvo="bloco de notas")
        self._ok("o que está aberto?", "janela_listar")

    def test_nao_confunde_com_a_propria_lundercode(self):
        self._ok("abrir o painel", "ir")
        self._ok("abre o terminal", "terminal")
        self.assertIsNone(comandos.interpretar("abre o freebuff"))
        for t in ("fechar o chat", "fecha tudo", "olá, tudo bem?", "abre o projeto novo", "abre o claude code"):
            self.assertIsNone(comandos.interpretar(t), t)


class TestJanelas(unittest.TestCase):
    def test_consulta_curta_ou_perigosa(self):
        for q in ("a", "ab", "chrome; rm -rf /", "x|y z", "$(ls)"):
            with self.assertRaises(J.ErroJanela):
                J.agir(q, "fechar")

    def test_abrir_recusa_scripts_e_caminhos(self):
        for n in ("malware.bat", "..\\x\\y", "/bin/sh", "a.ps1", "x" * 80, "run.py"):
            with self.assertRaises(J.ErroJanela):
                J.abrir(n)

    def test_protegido_nao_encerra(self):
        fake = [{"pid": 4321, "nome": "svchost"}]
        with mock.patch.object(J, "processos", return_value=fake), mock.patch.object(J, "janelas", return_value=[]):
            r = J.agir("svchost", "encerrar", forcar=True)
        self.assertFalse(r["ok"])

    def test_propria_lundercode_nao_encerra(self):
        fake = [{"pid": os.getpid(), "nome": "python3"}]
        with mock.patch.object(J, "processos", return_value=fake), mock.patch.object(J, "janelas", return_value=[]):
            r = J.agir("python3", "encerrar", forcar=True)
        self.assertFalse(r["ok"])

    def test_janela_minimizar_usa_backend(self):
        js = [{"id": "0x1", "titulo": "Musica", "pid": 77, "processo": "spotify", "minimizada": False, "propria": False}]
        with mock.patch.object(J, "janelas", return_value=js), mock.patch.object(J, "processos", return_value=[]), \
                mock.patch.object(J, "_agir_janela") as ag:
            r = J.agir("spotify", "minimizar")
        self.assertTrue(r["ok"])
        ag.assert_called_once()
        self.assertEqual(ag.call_args[0][1], "minimizar")

    def test_janela_de_sistema_e_ignorada(self):
        js = [{"id": "0x2", "titulo": "x", "pid": 5, "processo": "winlogon", "minimizada": False, "propria": False}]
        with mock.patch.object(J, "janelas", return_value=js), mock.patch.object(J, "processos", return_value=[]), \
                mock.patch.object(J, "_agir_janela") as ag:
            r = J.agir("winlogon", "fechar")
        self.assertFalse(r["ok"])
        ag.assert_not_called()

    @unittest.skipUnless(J.psutil and os.name != "nt", "precisa de psutil no Linux/macOS")
    def test_encerrar_processo_real(self):
        pasta = tempfile.mkdtemp()
        nome = "lundercodealvo" + str(os.getpid())
        alvo = Path(pasta) / nome
        # Não usar symlink para o "sleep": o coreutils do Ubuntu (uutils) recusa executar
        # utilitários renomeados ("Security violation"). Um script Python com nome próprio
        # mantém o processo vivo e testa a mesma busca por nome/caminho.
        alvo.write_text(f"#!{sys.executable}\nimport time\ntime.sleep(60)\n", encoding="utf-8")
        os.chmod(alvo, 0o755)
        p = subprocess.Popen([str(alvo)])
        try:
            time.sleep(0.3)
            r = J.agir(nome, "encerrar")
            self.assertTrue(r.get("precisa_confirmar"))
            self.assertIsNone(p.poll())          # sem confirmação nada acontece
            r = J.agir(nome, "encerrar", forcar=True)
            self.assertTrue(r["ok"], r)
            p.wait(5)
            self.assertIsNotNone(p.poll())
        finally:
            if p.poll() is None:
                p.kill()
            shutil.rmtree(pasta, ignore_errors=True)


class TestSegurancaRegistro(unittest.TestCase):
    def test_registro_e_atraso(self):
        with tempfile.TemporaryDirectory() as d:
            r = seguranca.Registro(Path(d) / "s.log")
            self.assertEqual(r.atraso(), 0)
            for i in range(10):
                r.registrar("recusado:token", f"GET /api/x{i}")
            self.assertGreater(r.atraso(), 0)
            self.assertIn("recusado:token", (Path(d) / "s.log").read_text())
            self.assertEqual(len(r.recentes(5)), 5)
            if os.name != "nt":
                self.assertEqual((Path(d) / "s.log").stat().st_mode & 0o077, 0)

    def test_arquivo_rotaciona(self):
        with tempfile.TemporaryDirectory() as d:
            r = seguranca.Registro(Path(d) / "s.log")
            r.registrar("a", "x" * 150)
            (Path(d) / "s.log").write_bytes(b"x" * (seguranca.MAX_ARQUIVO + 10))
            r.registrar("b", "y")
            self.assertTrue((Path(d) / "s.log.1").exists())


class TestApiV190(Base):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.app.mobile_only = False

    def test_cabecalhos_extra(self):
        h = self.pedir("/api/estado").headers
        self.assertEqual(h["X-Frame-Options"], "SAMEORIGIN")
        self.assertIn("camera=()", h["Permissions-Policy"])

    def test_token_na_url_so_onde_precisa(self):
        # GET comum com ?t= deixa de valer; POST também
        for caminho in ("/api/estado",):
            with self.assertRaises(urllib.error.HTTPError) as c:
                urllib.request.urlopen(f"{self.base}{caminho}?t={self.app.token}", timeout=10)
            self.assertEqual(c.exception.code, 401)
        req = urllib.request.Request(f"{self.base}/api/comando?t={self.app.token}", data=b"{}", headers={"Content-Type": "application/json"})
        with self.assertRaises(urllib.error.HTTPError) as c:
            urllib.request.urlopen(req, timeout=10)
        self.assertEqual(c.exception.code, 401)

    def test_recusa_vai_para_o_log(self):
        with self.assertRaises(urllib.error.HTTPError):
            self.pedir("/api/estado", token=False)
        self.assertTrue(any(e["evento"] == "recusado:token" for e in self.app.seguranca.recentes(20)))

    def test_api_seguranca(self):
        r = json.load(self.pedir("/api/seguranca"))
        self.assertTrue(r["auditoria"][0]["ok"])
        self.assertIn("eventos", r)

    def test_listar_janelas_e_acao(self):
        js = [{"id": "0x1", "titulo": "Musica", "pid": 77, "processo": "spotify", "minimizada": False, "propria": False},
              {"id": "0x9", "titulo": "LunderCode", "pid": 1, "processo": "python", "minimizada": False, "propria": True}]
        with mock.patch.object(J, "janelas", return_value=js), mock.patch.object(J, "processos", return_value=[]), \
                mock.patch.object(J, "_agir_janela") as ag:
            lista = json.load(self.pedir("/api/janelas"))["lista"]
            self.assertEqual([j["id"] for j in lista], ["0x1"])
            r = json.load(self.pedir("/api/janelas/acao", {"id": "0x1", "operacao": "minimizar"}))
            self.assertTrue(r["ok"])
            r = json.load(self.pedir("/api/janelas/acao", {"id": "0x9", "operacao": "fechar"}))
            self.assertFalse(r["ok"])
            self.assertEqual(ag.call_count, 1)

    def test_comando_encerrar_pede_confirmacao(self):
        fake = [{"pid": 999991, "nome": "meuapp"}]
        fake_psutil = mock.Mock()
        fake_psutil.Error = Exception
        fake_psutil.TimeoutExpired = TimeoutError
        with mock.patch.object(J, "psutil", fake_psutil), \
                mock.patch.object(J, "processos", return_value=fake), \
                mock.patch.object(J, "janelas", return_value=[]), \
                mock.patch.object(fake_psutil, "Process") as P:
            r = json.load(self.pedir("/api/comando", {"texto": "encerra o meuapp"}))
            self.assertTrue(r["confirmar"])
            self.assertNotIn(mock.call(999991), P.call_args_list)
            # outra frase cancela a confirmação
            json.load(self.pedir("/api/comando", {"texto": "oi tudo bem"}))
            r = json.load(self.pedir("/api/comando", {"texto": "sim"}))
            self.assertEqual(r["acao"], None)
            self.assertNotIn(mock.call(999991), P.call_args_list)
            json.load(self.pedir("/api/comando", {"texto": "encerra o meuapp"}))
            r = json.load(self.pedir("/api/comando", {"texto": "sim"}))
            self.assertEqual(r["acao"], "janela")
            self.assertTrue(r["ok"], r)
            P.assert_any_call(999991)

    def test_abrir_app_desconhecido_vira_conversa(self):
        with mock.patch.object(J, "abrir", side_effect=J.ErroJanela("nao achei")):
            r = json.load(self.pedir("/api/comando", {"texto": "abre o relatorio de vendas"}))
        self.assertIsNone(r["acao"])

    def test_listar_no_chat(self):
        with mock.patch.object(J, "janelas", return_value=[{"id": "1", "titulo": "t", "pid": 5, "processo": "spotify", "minimizada": False, "propria": False}]), \
                mock.patch.object(J, "processos", return_value=[]):
            r = json.load(self.pedir("/api/comando", {"texto": "o que está aberto?"}))
        self.assertIn("spotify", r["fala"])


class TestPesquisa(unittest.TestCase):
    def test_frases(self):
        r = comandos.interpretar("LunderCode, pesquise no Google formas de ganhar dinheiro com programas")
        self.assertEqual((r["acao"], r["consulta"], r["aberto"]), ("pesquisar", "formas de ganhar dinheiro com programas", False))
        r = comandos.interpretar("procure na internet alternativas open source ao photoshop")
        self.assertTrue(r["aberto"])
        r = comandos.interpretar("busque no github bibliotecas de animação 3d")
        self.assertEqual(r["consulta"], "bibliotecas de animação 3d")
        for t in ("procura o erro no codigo", "acha o arquivo X", "pesquise", "pesquise no google"):
            self.assertIsNone(comandos.interpretar(t), t)

    def test_pesquisa_completa(self):
        from lundercode import pesquisa as P
        ddg = '<a class="result__a" href="https://exemplo.org/a">Titulo A</a><a class="result__snippet">texto a</a>'
        gh = {"items": [{"full_name": "x/y", "html_url": "https://github.com/x/y", "stargazers_count": 9, "description": "d", "license": {"spdx_id": "MIT"}}]}
        with mock.patch.object(P, "_abrir", return_value=ddg.encode()), mock.patch.object(P, "_json", return_value=gh):
            r = P.pesquisa_completa("editor 3d open source", True)
        self.assertEqual(len(r["fontes"]), 2)
        self.assertIn("x/y", r["contexto"])
        with mock.patch.object(P, "_abrir", side_effect=P.ErroPesquisa("sem rede")), mock.patch.object(P, "_json", return_value=gh):
            self.assertEqual(len(P.pesquisa_completa("x y", True)["fontes"]), 1)   # uma fonte cai, a outra segue
        with mock.patch.object(P, "_abrir", side_effect=P.ErroPesquisa("sem rede")):
            with self.assertRaises(P.ErroPesquisa):
                P.pesquisa_completa("x y", False)


class TestPesquisaApi(Base):
    def test_comando_pesquisar(self):
        from lundercode import pesquisa as P
        with mock.patch.object(P, "pesquisa_completa", return_value={"contexto": "1. A | https://a.org", "fontes": [{"titulo": "A", "url": "https://a.org", "trecho": ""}]}):
            r = json.load(self.pedir("/api/comando", {"texto": "pesquise no google formas de fazer X"}))
        self.assertEqual(r["acao"], "pesquisar")
        self.assertEqual(len(r["fontes"]), 1)
        with mock.patch.object(P, "pesquisa_completa", side_effect=P.ErroPesquisa("sem rede")):
            r = json.load(self.pedir("/api/comando", {"texto": "pesquise formas de fazer X"}))
        self.assertEqual(r["acao"], "erro")


if __name__ == "__main__":
    unittest.main()
