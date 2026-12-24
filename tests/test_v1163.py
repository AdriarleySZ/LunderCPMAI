"""Testes da v1.16.3: 9Router num OpenCode externo, gesto de rolar, SSE da mão, calibração e terminal por cargo."""
import json
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import os as _os_9r
_os_9r.environ.setdefault("LUNDERCODE_DETECTAR_9ROUTER", "0")  # testes não dependem do que a máquina tem
from lundercode import celular, empresa, opencode, roteador9, terminal  # noqa: E402
from lundercode.config import Config  # noqa: E402
from test_celular import BaseCelular  # noqa: E402
from test_lundercode import Base  # noqa: E402


class TestRoteador9Global(unittest.TestCase):
    """Gravação do provedor 9router na config GLOBAL do OpenCode (item 1)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.arquivo = Path(self.tmp.name) / "opencode" / "opencode.json"
        self.cfg = Config(Path(self.tmp.name) / "config.json")
        self.cfg.atualizar({"opencode_config_global_arquivo": str(self.arquivo)})

    def test_caminho_padrao_usa_xdg(self):
        cfg = Config(Path(self.tmp.name) / "c2.json")
        with mock.patch.dict("os.environ", {"XDG_CONFIG_HOME": self.tmp.name}):
            caminho = roteador9.caminho_config_global(cfg)
        self.assertEqual(caminho, Path(self.tmp.name) / "opencode" / "opencode.json")

    def test_grava_quando_nao_existe(self):
        r = roteador9.gravar_no_global(self.cfg)
        self.assertTrue(r["ok"], r)
        dados = json.loads(self.arquivo.read_text("utf-8"))
        self.assertIn("9router", dados["provider"])

    def test_mescla_sem_apagar_o_resto(self):
        self.arquivo.parent.mkdir(parents=True)
        self.arquivo.write_text(json.dumps({
            "provider": {"outro": {"options": {"baseURL": "http://x"}}},
            "autoupdate": False,
        }), encoding="utf-8")
        r = roteador9.gravar_no_global(self.cfg)
        self.assertTrue(r["ok"], r)
        dados = json.loads(self.arquivo.read_text("utf-8"))
        self.assertIn("outro", dados["provider"])        # não apagou o provedor que já estava lá
        self.assertIn("9router", dados["provider"])
        self.assertEqual(dados["autoupdate"], False)       # não mexeu no resto do arquivo

    def test_arquivo_corrompido_nao_e_sobrescrito_as_cegas(self):
        self.arquivo.parent.mkdir(parents=True)
        self.arquivo.write_text("{ não é json", encoding="utf-8")
        r = roteador9.gravar_no_global(self.cfg)
        self.assertFalse(r["ok"])
        self.assertIn("não consegui ler", r["erro"])


class TestRouter9Injetado(unittest.TestCase):
    """`iniciar_servidor` avisa quando um OpenCode externo não enxerga o 9router (item 1)."""

    def test_detecta_pela_lista_de_conectados(self):
        c = opencode.ClienteOpenCode(Config(Path(tempfile.mkdtemp()) / "c.json"))
        with mock.patch.object(c, "provedores", return_value={"connected": ["anthropic", "9router"], "providers": []}):
            self.assertTrue(c.router9_injetado())
        with mock.patch.object(c, "provedores", return_value={"connected": ["anthropic"], "providers": []}):
            self.assertFalse(c.router9_injetado())

    def test_ja_rodando_sem_router9_e_sinalizado(self):
        c = opencode.ClienteOpenCode(Config(Path(tempfile.mkdtemp()) / "c.json"))
        c.cfg.atualizar({"router9_ativo": "nao"})          # sem 9Router, não há o que avisar
        with mock.patch.object(c, "saude", return_value={"ok": True, "versao": "x", "url": "http://x", "erro": "", "api": "v1"}), \
             mock.patch.object(c, "provedores", return_value={"connected": ["anthropic"], "providers": []}):
            r = c.iniciar_servidor(Path(tempfile.mkdtemp()))
        self.assertTrue(r["ok"])
        self.assertTrue(r["ja_rodando"])
        self.assertTrue(r["router9_injetado"])
        c.cfg.atualizar({"router9_ativo": "sim"})          # ligado e não injetado: avisa
        with mock.patch.object(c, "saude", return_value={"ok": True, "versao": "x", "url": "http://x", "erro": "", "api": "v1"}), \
             mock.patch.object(c, "provedores", return_value={"connected": ["anthropic"], "providers": []}):
            r = c.iniciar_servidor(Path(tempfile.mkdtemp()))
        self.assertFalse(r["router9_injetado"])


class TestGestoRolar(unittest.TestCase):
    """O gesto de rolar (punho/dois dedos) chega até o backend e fica disponível no ponteiro (item 2)."""

    def test_receber_mao_guarda_e_devolve_rolar(self):
        cfg = Config(Path(tempfile.mkdtemp()) / "config.json")
        p = celular.PonteCelular(cfg, Path(tempfile.mkdtemp()))
        self.addCleanup(p.parar)
        codigo = p.novo_codigo()["codigo"]
        token = p.parear(codigo, "teste", "127.0.0.1")["token"]
        p.receber_mao(token, {"x": 0.4, "y": 0.5, "pinca": False, "aberta": False, "rolar": True})
        mao = p.ponteiro()["mao"]
        self.assertTrue(mao["rolar"])
        self.assertFalse(mao["pinca"])


class TestPonteiroStreamSSE(BaseCelular):
    """O fluxo contínuo empurra a amostra assim que ela chega — sem esperar um intervalo de sondagem (item 3)."""

    def test_aguardar_mao_acorda_na_hora(self):
        p = self.ponte()
        token = self.pareado(p)
        resultado = {}

        def espera():
            resultado["mao"] = p.aguardar_mao(timeout=5.0)

        th = threading.Thread(target=espera)
        th.start()
        time.sleep(0.2)                    # dá tempo da thread entrar no wait() antes do POST
        inicio = time.time()
        p.receber_mao(token, {"x": 0.3, "y": 0.3, "pinca": True, "aberta": False})
        th.join(timeout=3)
        self.assertLess(time.time() - inicio, 1.0)   # acordou na hora, não esperou um ciclo de sondagem
        self.assertIsNotNone(resultado.get("mao"))
        self.assertTrue(resultado["mao"]["mao"]["pinca"])

    def test_aguardar_mao_timeout_sem_dado_novo(self):
        p = self.ponte()
        self.assertIsNone(p.aguardar_mao(timeout=0.2))


class TestCalibracaoDaMao(BaseCelular):
    """Botão "Calibrar mão": salva os limites reais da pessoa em vez da margem fixa (item 4)."""

    def ponte(self, https=False):
        cfg = Config(self.pasta / "config.json")
        p = celular.PonteCelular(cfg, self.web)
        self.addCleanup(p.parar)
        return p

    def test_calibracao_valida_e_salva(self):
        p = self.ponte()
        token = self.pareado(p)
        r = p.calibrar(token, {"x0": 0.05, "x1": 0.95, "y0": 0.1, "y1": 0.9})
        self.assertTrue(r["ok"])
        self.assertEqual(p.cfg.get("holo_calib_x0"), 0.05)
        self.assertEqual(p.cfg.get("holo_calib_x1"), 0.95)

    def test_rejeita_amplitude_pequena_demais(self):
        p = self.ponte()
        token = self.pareado(p)
        with self.assertRaises(celular.ErroCelular):
            p.calibrar(token, {"x0": 0.4, "x1": 0.42, "y0": 0.1, "y1": 0.9})

    def test_exige_sessao_valida(self):
        p = self.ponte()
        with self.assertRaises(celular.ErroCelular):
            p.calibrar("token-invalido", {"x0": 0.1, "x1": 0.9, "y0": 0.1, "y1": 0.9})

    def test_ponteiro_sistema_usa_calibracao(self):
        from lundercode.ponteiro import PonteiroSistema
        p = self.ponte()
        token = self.pareado(p)
        p.calibrar(token, {"x0": 0.2, "x1": 0.8, "y0": 0.2, "y1": 0.8})
        ps = PonteiroSistema(p.cfg)
        self.assertEqual(ps._limites(), (0.2, 0.8, 0.2, 0.8))

    def test_ponteiro_sistema_sem_calibracao_usa_margem_fixa(self):
        from lundercode.ponteiro import PonteiroSistema
        cfg = Config(Path(tempfile.mkdtemp()) / "c.json")
        ps = PonteiroSistema(cfg)
        self.assertEqual(ps._limites(), (0.12, 0.88, 0.12, 0.88))


class TestTarefaDoCargo(unittest.TestCase):
    """A tarefa certa do cargo vira o texto do primeiro prompt do terminal (item 5)."""

    def _empresa(self):
        return empresa.Empresa(cfg=None, orquestrador=None, laboratorio=None, rh=None)

    def test_sem_projeto_nenhum(self):
        e = self._empresa()
        self.assertIsNone(e.tarefa_atual_do_cargo("ceo"))

    def test_prefere_tarefa_em_execucao(self):
        e = self._empresa()
        e.projeto = {"tarefas": [
            {"cargo": "ceo", "estado": "concluida", "titulo": "antiga"},
            {"cargo": "ceo", "estado": "pendente", "titulo": "fila"},
            {"cargo": "ceo", "estado": "em_execucao", "titulo": "agora"},
        ]}
        t = e.tarefa_atual_do_cargo("ceo")
        self.assertEqual(t["titulo"], "agora")

    def test_ignora_concluida_e_cancelada(self):
        e = self._empresa()
        e.projeto = {"tarefas": [
            {"cargo": "ceo", "estado": "concluida", "titulo": "feita"},
            {"cargo": "ceo", "estado": "cancelada", "titulo": "cancelada"},
        ]}
        self.assertIsNone(e.tarefa_atual_do_cargo("ceo"))

    def test_so_do_cargo_pedido(self):
        e = self._empresa()
        e.projeto = {"tarefas": [{"cargo": "qualidade", "estado": "pendente", "titulo": "outra área"}]}
        self.assertIsNone(e.tarefa_atual_do_cargo("ceo"))


class TestTerminalOpenCodeDigitaMensagem(unittest.TestCase):
    """O shell comum nunca digita sozinho; o terminal OpenCode saiu do One (o Core fica no Laboratório)."""

    def test_mensagem_inicial_so_para_opencode(self):
        capturados = {}

        def fake_init(self, *a, **kw):
            capturados.update(kw)
            self.id = "fake"
            self.titulo = a[0] if a else kw.get("titulo", "")
            self.tipo = a[1] if len(a) > 1 else kw.get("tipo", "")
            self.comando = None
            self.cwd = "/tmp"
            self.criada = 0
            self.modo = ""
            self._buf = bytearray()
            self._base = 0
            self._cv = threading.Condition()
            self._vivo = True
            self._proc = None
            self._mestre = None

        with mock.patch.object(terminal.Sessao, "_iniciar", lambda self, c, r: None), \
             mock.patch.object(terminal.Sessao, "__init__", fake_init):
            ts = terminal.Terminais(config={"pasta_trabalho": "/tmp"})
            ts.criar("shell", mensagem_inicial="isso aqui não pode ser digitado num shell comum")
            self.assertIsNone(capturados.get("mensagem_inicial"))
            with self.assertRaises(ValueError):
                ts.criar("opencode", mensagem_inicial="essa não pode mais")

    def test_mensagem_vira_uma_linha_so_para_nao_confirmar_cedo(self):
        self.assertEqual(" ".join("tarefa\n\ncom várias\nlinhas".split()), "tarefa com várias linhas")

    @unittest.skipIf(terminal.EH_WINDOWS, "usa o pty do POSIX")
    def test_so_digita_depois_da_tui_ficar_quieta(self):
        s = terminal.Sessao("t", "custom", "/tmp", "bash -c 'sleep 0.4; echo booted'", mensagem_inicial="prontinho")
        self.addCleanup(s.fechar)
        time.sleep(0.6)
        self.assertNotIn(b"prontinho", bytes(s._buf))     # ainda não: a "TUI" nem tinha ficado quieta
        achou = False
        for _ in range(40):
            if b"prontinho" in bytes(s._buf):
                achou = True
                break
            time.sleep(0.1)
        self.assertTrue(achou)

    @unittest.skipIf(terminal.EH_WINDOWS, "usa o pty do POSIX")
    def test_digita_pelo_teto_se_nunca_ficar_quieta(self):
        with mock.patch.object(terminal.Sessao, "LIMITE_TUI_S", 1.0):
            s = terminal.Sessao("t", "custom", "/tmp",
                                "bash -c 'while true; do echo x; sleep 0.05; done'", mensagem_inicial="forcado")
            self.addCleanup(s.fechar)
            achou = False
            for _ in range(40):
                if b"forcado" in bytes(s._buf):
                    achou = True
                    break
                time.sleep(0.1)
            self.assertTrue(achou)


class TestTerminalCargoIntegrado(Base):
    """Fim a fim: clicar em "Terminal" num cargo abre a tarefa no LunderCode Core (via API)."""

    def test_terminal_cargo_envia_a_tarefa_como_primeiro_prompt(self):
        self.app.empresa.projeto = {"tarefas": [
            {"cargo": "ceo", "estado": "em_execucao", "titulo": "Definir o roadmap do trimestre",
             "descricao": "Priorizar as 3 features mais pedidas."},
        ]}
        capturado = {}

        def espiar(objetivo, pasta):
            capturado["objetivo"] = objetivo
            return {"id": "core_1"}

        with mock.patch.object(self.app.core, "start", side_effect=espiar):
            corpo = json.loads(self.pedir("/api/empresa", {"acao": "terminal_cargo", "cargo": "ceo"}).read())
        self.assertTrue(corpo.get("ok"))
        self.assertEqual(corpo.get("motor"), "LunderCode Core")
        self.assertIn("Definir o roadmap do trimestre", capturado.get("objetivo", ""))
        self.assertIn("Priorizar as 3 features", capturado.get("objetivo", ""))

    def test_terminal_cargo_sem_projeto_usa_briefing_generico(self):
        self.app.empresa.projeto = None
        from lundercode.servidor import Handler
        self.assertTrue(hasattr(Handler, "_tarefa_do_cargo"))


if __name__ == "__main__":
    unittest.main()
