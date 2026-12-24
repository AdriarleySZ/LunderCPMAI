"""Testes do servidor da LunderCode (sem rede e sem OpenCode de verdade)."""

import base64
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lundercode.config import Config  # noqa: E402
from lundercode.servidor import Aplicativo, criar_servidor  # noqa: E402

def sse(resp):
    """Lê eventos SSE de uma resposta: lista de (evento, dados)."""
    eventos, ev = [], None
    for linha in resp:
        linha = linha.decode("utf-8").rstrip("\n")
        if linha.startswith("event:"):
            ev = linha[6:].strip()
        elif linha.startswith("data:") and ev:
            eventos.append((ev, json.loads(linha[5:])))
            ev = None
    return eventos


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        web = Path(cls.tmp.name) / "web"
        web.mkdir()
        (web / "index.html").write_text("<html>__TOKEN__</html>", encoding="utf-8")
        (web / "app.js").write_text("console.log(1)", encoding="utf-8")
        (Path(cls.tmp.name) / "segredo.txt").write_text("nao pode ler", encoding="utf-8")
        cfg = Config(Path(cls.tmp.name) / "config.json")
        cfg.atualizar({"pasta_trabalho": str(Path(cls.tmp.name) / "trabalho")})
        cls.app = Aplicativo(web, cfg)
        # porta 0 = o sistema escolhe uma livre: classes de teste em sequência não disputam a mesma porta
        cls.servidor = criar_servidor(cls.app, 0)
        threading.Thread(target=cls.servidor.serve_forever, daemon=True).start()
        cls.porta = cls.servidor.server_address[1]
        cls.base = f"http://127.0.0.1:{cls.porta}"

    @classmethod
    def tearDownClass(cls):
        cls.app.terminais.fechar_todas()
        cls.servidor.shutdown()
        cls.servidor.server_close()   # sem isso o socket fica aberto e a próxima classe herda a porta
        cls.tmp.cleanup()

    def pedir(self, caminho, dados=None, token=True, cabecalhos=None):
        h = {"Content-Type": "application/json"}
        if token:
            h["X-LunderCode-Token"] = self.app.token
        h.update(cabecalhos or {})
        req = urllib.request.Request(self.base + caminho, data=json.dumps(dados).encode() if dados is not None else None, headers=h)
        return urllib.request.urlopen(req, timeout=20)


class TestInicializacaoEAtualizacao(Base):
    def test_comando_de_inicio(self):
        from lundercode import inicializacao
        self.assertEqual(inicializacao.comando(frozen=True, exe="C:/Apps/LunderCode.exe"), '"C:/Apps/LunderCode.exe" --sem-navegador --bandeja')
        c = inicializacao.comando(frozen=False, python="/usr/bin/python3", script="/x/lundercode_app.py")
        self.assertEqual(c, '"/usr/bin/python3" "/x/lundercode_app.py" --sem-navegador --bandeja')

    def test_iniciar_com_o_computador_no_linux(self):
        from unittest import mock
        from lundercode import inicializacao
        if not sys.platform.startswith("linux"):
            self.skipTest("teste do autostart do Linux")
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": d}):
            self.assertFalse(inicializacao.ativo())
            self.assertTrue(inicializacao.definir(True, cmd='"/usr/bin/python3" "/a b/lundercode_app.py" --bandeja'))
            arq = Path(d) / "autostart" / "lundercode.desktop"
            self.assertIn("Exec=/usr/bin/python3 '/a b/lundercode_app.py' --bandeja", arq.read_text("utf-8"))
            self.assertTrue(inicializacao.ativo())
            self.assertFalse(inicializacao.definir(False))
            self.assertFalse(arq.exists())

    def test_rotas_de_inicializacao(self):
        from unittest import mock
        with mock.patch("lundercode.servidor.inicializacao.definir") as definir, mock.patch("lundercode.servidor.inicializacao.ativo", return_value=True), mock.patch("lundercode.servidor.inicializacao.suportado", return_value=True):
            r = json.load(self.pedir("/api/inicializacao", {"ativo": True}))
            definir.assert_called_once_with(True)
            self.assertTrue(r["ativo"])
        self.assertIn("versao", json.load(self.pedir("/api/inicializacao")))

    def test_comparar_versoes(self):
        from lundercode import atualizacao as at
        self.assertTrue(at.mais_nova("v1.2.0", "1.1.0"))
        self.assertTrue(at.mais_nova("1.10.0", "1.9.9"))
        self.assertFalse(at.mais_nova("v1.1.0", "1.1.0"))
        self.assertFalse(at.mais_nova("1.1", "1.1.0"))
        self.assertTrue(at.mais_nova("2", "1.9.9"))

    def test_verificar_atualizacao(self):
        from lundercode import atualizacao as at

        class Resp:
            def __init__(self, d): self._d = d
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self): return json.dumps(self._d).encode()

        at._cache.clear()
        falso = lambda req, timeout=0: Resp({"tag_name": "v9.0.0", "html_url": "https://github.com/a/b/releases/tag/v9.0.0",
                                              "assets": [{"name": "LunderCode.exe", "browser_download_url": "https://github.com/a/b/releases/download/v9.0.0/LunderCode.exe"}]})
        r = at.verificar("a/b", "1.1.0", abrir=falso)
        self.assertTrue(r["nova"])
        self.assertEqual(r["ultima"], "v9.0.0")
        self.assertTrue(r["arquivo"].endswith("LunderCode.exe"))
        self.assertFalse(at.verificar("", "1.1.0")["configurado"])
        self.assertIn("erro", at.verificar("isto não é repo", "1.1.0"))
        at._cache.clear()
        mau = lambda req, timeout=0: Resp({"tag_name": "v9", "html_url": "javascript:alert(1)", "assets": [{"name": "x.exe", "browser_download_url": "javascript:alert(2)"}]})
        r2 = at.verificar("a/b", "1.0.0", abrir=mau)
        self.assertTrue(r2["url"].startswith("https://github.com/a/b"))
        self.assertEqual(r2["arquivo"], "")

    def test_rota_atualizacao_usa_o_repositorio_configurado(self):
        from unittest import mock
        self.app.cfg.atualizar({"repositorio_github": "dono/repo", "avisar_atualizacao": True})
        with mock.patch("lundercode.servidor.atualizacao.verificar", return_value={"configurado": True, "nova": True}) as v:
            self.assertTrue(json.load(self.pedir("/api/atualizacao?forcar=1"))["nova"])
            self.assertEqual(v.call_args.args[0], "dono/repo")
            self.assertTrue(v.call_args.kwargs["forcar"])
        self.app.cfg.atualizar({"repositorio_github": ""})


class TestSeguranca(Base):
    def test_sem_token(self):
        with self.assertRaises(urllib.error.HTTPError) as c:
            self.pedir("/api/estado", token=False)
        self.assertEqual(c.exception.code, 401)

    def test_origem_estranha(self):
        with self.assertRaises(urllib.error.HTTPError) as c:
            self.pedir("/api/estado", cabecalhos={"Origin": "http://site-malicioso.com"})
        self.assertEqual(c.exception.code, 401)

    def test_host_estranho_dns_rebinding(self):
        with self.assertRaises(urllib.error.HTTPError) as c:
            self.pedir("/api/estado", cabecalhos={"Host": "malicioso.com"})
        self.assertEqual(c.exception.code, 403)

    def test_pagina_recebe_token_e_bloqueia_fora_da_pasta(self):
        html = urllib.request.urlopen(self.base + "/").read().decode()
        self.assertIn(self.app.token, html)
        with self.assertRaises(urllib.error.HTTPError) as c:
            urllib.request.urlopen(self.base + "/..%2fsegredo.txt")
        self.assertEqual(c.exception.code, 404)


class TestServidor(Base):
    def test_estado_sem_motores_locais_antigos(self):
        e = json.load(self.pedir("/api/estado"))
        self.assertIn("core", e)
        self.assertNotIn("ollama", e)

    def test_rotas_antigas_nao_existem_mais(self):
        for rota, dados in (("/api/openjarvis", None), ("/api/modelo?nome=x", None), ("/api/pull", {"modelo": "x"})):
            with self.assertRaises(urllib.error.HTTPError) as c:
                self.pedir(rota, dados)
            self.assertEqual(c.exception.code, 404, rota)

    def test_motor_antigo_na_configuracao_volta_para_gemini(self):
        cfg = Config(Path(self.tmp.name) / "antiga.json")
        cfg._d["motor"] = "motor-que-nao-existe"
        cfg._salvar()
        self.assertEqual(Config(Path(self.tmp.name) / "antiga.json")["motor"], "gemini")

    def test_erro_interno_nao_vaza_detalhe_para_o_cliente(self):
        segredo = "SEGREDO-NO-TRACEBACK-123"
        with mock.patch("lundercode.servidor.Handler._estado", side_effect=RuntimeError(segredo)):
            with self.assertRaises(urllib.error.HTTPError) as c:
                self.pedir("/api/estado")
        self.assertEqual(c.exception.code, 500)
        corpo = c.exception.read().decode()
        self.assertNotIn(segredo, corpo)
        self.assertNotIn("RuntimeError", corpo)
        self.assertEqual(json.loads(corpo)["erro"], "erro interno do servidor")
        # o detalhe fica no registro local, para quem mantém o app
        self.assertTrue(any(segredo in e["detalhe"] for e in self.app.seguranca.recentes(10)))

    def test_sse_recusa_conexoes_alem_do_limite(self):
        from lundercode import servidor
        for _ in range(servidor._SSE_MAX_CONEXOES):
            self.assertTrue(self.app.sse_reservar("empresa"))
        try:
            with self.assertRaises(urllib.error.HTTPError) as c:
                urllib.request.urlopen(self.base + "/api/empresa/eventos?t=" + self.app.token, timeout=5)
            self.assertEqual(c.exception.code, 429)
        finally:
            for _ in range(servidor._SSE_MAX_CONEXOES):
                self.app.sse_liberar("empresa")

    def test_sse_so_envia_estado_quando_muda_e_libera_a_vaga(self):
        from lundercode import servidor
        with mock.patch.object(servidor, "_SSE_INTERVALO_S", 0.05), mock.patch.object(servidor, "_SSE_BATIMENTO_S", 0.4):
            resp = urllib.request.urlopen(self.base + "/api/empresa/eventos?t=" + self.app.token, timeout=5)
            estados = batimentos = 0
            fim = time.time() + 1.5
            while time.time() < fim:
                linha = resp.readline().decode("utf-8")
                if linha.startswith("event: estado"):
                    estados += 1
                elif linha.startswith(": batimento"):
                    batimentos += 1
            resp.close()
            for _ in range(60):                  # a thread do servidor percebe o cliente que saiu no próximo batimento
                if not self.app._sse_ativos.get("empresa"):
                    break
                time.sleep(0.1)
        self.assertEqual(estados, 1, "sem mudança de estado, só o primeiro envio é esperado")
        self.assertGreaterEqual(batimentos, 1)
        self.assertEqual(self.app._sse_ativos.get("empresa", 0), 0)


class TestTerminalEComandos(Base):
    def ler_ate(self, sid, texto, limite=8.0):
        resp = self.pedir(f"/api/term/{sid}/stream?t={self.app.token}")
        saida, fim = b"", time.time() + limite
        ev = None
        for linha in resp:
            linha = linha.decode().rstrip("\n")
            if linha.startswith("event:"):
                ev = linha[6:].strip()
            elif linha.startswith("data:") and ev == "d":
                saida += base64.b64decode(json.loads(linha[5:])["b"])
                if texto.encode() in saida or time.time() > fim:
                    break
            elif ev == "fim" or time.time() > fim:
                break
        resp.close()
        return saida.decode(errors="replace")

    def test_shell_interativo(self):
        s = json.load(self.pedir("/api/term/start", {"tipo": "shell"}))
        time.sleep(0.4)
        self.pedir(f"/api/term/{s['id']}/in", {"dados": "echo ola-$((40+2))\r"})
        self.assertIn("ola-42", self.ler_ate(s["id"], "ola-42"))
        self.pedir(f"/api/term/{s['id']}/close", {})

    def test_claude_code_saiu_da_interface(self):
        from lundercode import comandos
        for frase in ("LunderCode, abre o Claude Code no terminal", "abrir claude code com qwen3:8b",
                      "diga ao claude code: ola mundo"):
            self.assertIsNone(comandos.interpretar(frase), frase)
        self.assertIsNone(json.load(self.pedir("/api/comando", {"texto": "abre o claude code"}))["acao"])

    def test_freebuff_nao_e_mais_um_comando_especial(self):
        from lundercode import comandos
        self.assertIsNone(comandos.interpretar("LunderCode, abre o Freebuff"))
        self.assertIsNone(comandos.interpretar("diga ao freebuff: ola mundo"))

    def test_numeros_do_sistema_para_o_hud(self):
        r = json.load(self.pedir("/api/sistema"))
        for k in ("cpu", "ram", "disco", "bateria", "nucleos"):
            self.assertIn(k, r)
        for k in ("cpu", "ram", "disco"):
            self.assertTrue(r[k] is None or 0 <= r[k] <= 100, k)

    def test_conversa_comum_nao_vira_comando(self):
        self.assertIsNone(json.load(self.pedir("/api/comando", {"texto": "como faço um bolo?"}))["acao"])

    def test_terminal_nao_aceita_modelo_claude(self):
        # O tipo antigo "claude" deixou de existir; um tipo desconhecido cai num shell comum.
        s = json.load(self.pedir("/api/term/start", {"tipo": "claude", "modelo": "x; calc"}))
        self.assertEqual(s["tipo"], "claude")
        self.assertNotIn("claude", s.get("titulo", "").lower())
        self.pedir(f"/api/term/{s['id']}/close", {})


class TestBrainApi(Base):
    def setUp(self):
        super().setUp()
        from lundercode.memoria import Memoria
        self.app.cfg.atualizar({"lab_pasta": str(Path(self.tmp.name) / "trabalho"),
                                "memoria_arquivo": str(Path(self.tmp.name) / "brain-api.db")})
        self.app.memoria = Memoria(self.app.cfg)
        self.app.memoria.limpar()

    def test_criar_listar_editar_fixar_e_apagar(self):
        r = json.load(self.pedir("/api/memoria/criar", {
            "titulo": "Decisão de arquitetura", "conteudo": "Usar SQLite local.",
            "categoria": "decisoes", "tipo": "fato", "tags": ["sqlite"], "fixado": True}))
        mid = r["item"]["id"]
        self.assertEqual(r["item"]["categoria_nome"], "Decisões técnicas")
        lista = json.load(self.pedir("/api/memoria?q=sqlite"))
        self.assertEqual(lista["itens"][0]["id"], mid)
        self.assertEqual(lista["resumo"]["fixados"], 1)
        # Termo sem relação não pode devolver tudo só porque o item é um fato/fixado.
        vazio = json.load(self.pedir("/api/memoria?q=termo-que-nao-existe"))
        self.assertEqual(vazio["itens"], [])
        editado = json.load(self.pedir("/api/memoria/atualizar", {"id": mid, "conteudo": "Usar SQLite em WAL."}))
        self.assertIn("WAL", editado["item"]["conteudo"])
        item = json.load(self.pedir(f"/api/memoria/item?id={mid}"))
        self.assertEqual(len(item["item"]["historico"]), 1)
        outra = json.load(self.pedir("/api/memoria/criar", {
            "titulo": "Ligada à decisão", "conteudo": "Aponta para a decisão.",
            "categoria": "contexto", "relacoes": [mid]}))["item"]["id"]
        self.assertTrue(json.load(self.pedir("/api/memoria/apagar", {"id": mid}))["ok"])
        restante = json.load(self.pedir(f"/api/memoria/item?id={outra}"))["item"]
        self.assertEqual(restante["relacoes"], [])
        hist = self.app.memoria._exec("SELECT COUNT(*) AS n FROM memoria_historico WHERE memoria_id=?", (mid,), True)
        self.assertEqual(hist[0]["n"], 0)
        self.assertTrue(json.load(self.pedir("/api/memoria/apagar", {"id": outra}))["ok"])
        self.assertEqual(json.load(self.pedir("/api/memoria"))["resumo"]["total"], 0)

    def test_analisar_projeto_nao_inventa_e_cria_fatos(self):
        pasta = Path(self.tmp.name) / "trabalho"
        pasta.mkdir(exist_ok=True)
        (pasta / "README.md").write_text("# Trabalho\nProjeto real.", encoding="utf-8")
        (pasta / "tests").mkdir(exist_ok=True)
        (pasta / "tests" / "test_x.py").write_text("def test_x(): pass", encoding="utf-8")
        r = json.load(self.pedir("/api/memoria/analisar", {}))
        self.assertGreaterEqual(r["arquivos"], 2)
        lista = json.load(self.pedir("/api/memoria"))
        titulos = {i["titulo"] for i in lista["itens"]}
        self.assertIn("Arquitetura detectada", titulos)
        self.assertIn("Visão geral documentada", titulos)
        self.assertTrue(all(i["fonte"].startswith("Análise automática") for i in lista["itens"] if i["titulo"] in titulos))

    def test_projeto_nao_existe_vira_erro_claro(self):
        self.app.cfg.atualizar({"lab_pasta": str(Path(self.tmp.name) / "nao-existe")})
        with self.assertRaises(urllib.error.HTTPError) as c:
            self.pedir("/api/memoria/analisar", {})
        self.assertEqual(c.exception.code, 404)

    def test_contexto_nao_despeja_memoria_sem_relacao(self):
        self.pedir("/api/memoria/criar", {"titulo": "Assunto privado", "conteudo": "Conteúdo sem relação com a pergunta.",
                                          "categoria": "contexto"})
        vazio = json.load(self.pedir("/api/memoria/contexto?q=zzz"))
        self.assertEqual(vazio["usados"], [])
        self.assertNotIn("Assunto privado", vazio["texto"])
        self.pedir("/api/memoria/criar", {"titulo": "Preferência fixa", "conteudo": "Sempre responder em português.",
                                          "categoria": "preferencias", "fixado": True})
        sem_busca = json.load(self.pedir("/api/memoria/contexto?q="))
        self.assertEqual([u["titulo"] for u in sem_busca["usados"]], ["Preferência fixa"])

    def test_pasta_pessoal_nao_e_analisada_por_engano(self):
        pasta = Path(self.tmp.name) / "trabalho"
        pasta.mkdir(exist_ok=True)
        self.app.cfg.atualizar({"lab_pasta": "", "pasta_trabalho": str(pasta)})
        with mock.patch("pathlib.Path.home", return_value=pasta):
            with self.assertRaises(urllib.error.HTTPError) as c:
                self.pedir("/api/memoria/analisar", {})
        self.assertEqual(c.exception.code, 400)
        self.assertEqual(json.load(self.pedir("/api/memoria"))["resumo"]["total"], 0)


class TestRedeEJanela(Base):
    def test_erro_401_chega_inteiro_mesmo_com_corpo_grande(self):
        """Antes o servidor respondia 401 sem ler o corpo; no Windows isso derrubava a conexão ("Failed to fetch")."""
        import socket
        porta = self.servidor.server_address[1]
        corpo = json.dumps({"x": "a" * 200_000}).encode()
        s = socket.create_connection(("127.0.0.1", porta), timeout=5)
        s.sendall((f"POST /api/comando HTTP/1.1\r\nHost: 127.0.0.1:{porta}\r\nContent-Type: application/json\r\n"
                   f"X-LunderCode-Token: errado\r\nContent-Length: {len(corpo)}\r\n\r\n").encode() + corpo)
        resposta = b""
        while True:
            parte = s.recv(65536)
            if not parte:
                break
            resposta += parte
        s.close()
        self.assertIn(b"401", resposta.split(b"\r\n")[0])
        self.assertIn(b"Connection: close", resposta)

    def test_voz_natural_velocidade_e_falha_sem_derrubar(self):
        from lundercode import voz
        self.assertEqual(voz.ajuste_velocidade(1.0), "+0%")
        self.assertEqual(voz.ajuste_velocidade(1.2), "+20%")
        self.assertEqual(voz.ajuste_velocidade(0.8), "-20%")
        self.assertEqual(voz.ajuste_velocidade(9), "+100%")
        self.assertEqual(voz.ajuste_velocidade("x"), "+0%")
        from unittest import mock
        with mock.patch.object(voz, "sintetizar", side_effect=voz.ErroVoz("sem internet")):
            with self.assertRaises(urllib.error.HTTPError) as e:
                self.pedir("/api/tts", {"texto": "olá"})
        self.assertEqual(e.exception.code, 502)   # o navegador então usa a voz dele

    def test_vozes_neurais_sao_so_femininas(self):
        from lundercode import voz
        # O ElevenLabs é opcional (módulo elevenlabs.py, só age com chave e id de voz); a lista de vozes neurais não muda.
        c = self.app.cfg.publico()
        self.assertFalse([k for k in c if "eleven" in k.lower()])
        self.assertTrue(all("Neural" in v for v in voz.VOZES))
        # Vozes femininas neurais: português para o assistente e inglês para o tradutor.
        self.assertEqual(set(voz.VOZES), {
            "pt-BR-FranciscaNeural", "pt-BR-ThalitaMultilingualNeural",
            "en-US-AriaNeural", "en-US-JennyNeural", "en-GB-SoniaNeural",
        })
        from unittest import mock
        visto = {}
        def falso(texto, v, vel=1.0):
            visto["voz"] = v
            return b"ID3"
        self.pedir("/api/config", {"voz_natural": True, "voz_natural_voz": "pt-BR-AntonioNeural"})
        import lundercode.servidor as sv
        with mock.patch.object(sv.voz_mod, "sintetizar", side_effect=falso):
            self.pedir("/api/tts", {"texto": "oi"}).read()
        self.assertEqual(visto["voz"], "pt-BR-AntonioNeural")   # o servidor repassa; a troca para a feminina é feita dentro de voz.sintetizar
        try:
            voz.sintetizar("oi", "pt-BR-AntonioNeural")
        except voz.ErroVoz as e:
            self.assertNotIn("Antonio", str(e))

    def test_janela_acha_navegador_ou_devolve_none(self):
        from lundercode import janela
        r = janela.achar_navegador()
        self.assertTrue(r is None or Path(r).is_file())


class TestArquivosEConfig(Base):
    def test_salvar_dentro_da_pasta(self):
        r = json.load(self.pedir("/api/salvar", {"caminho": "app/main.py", "conteudo": "print(1)"}))
        self.assertTrue(Path(r["caminho"]).read_text() == "print(1)")

    def test_salvar_bloqueia_fuga_da_pasta(self):
        for ruim in ("../fora.txt", "..\\fora.txt", "C:/fora.txt", ""):
            with self.assertRaises(urllib.error.HTTPError, msg=ruim):
                self.pedir("/api/salvar", {"caminho": ruim, "conteudo": "x"})

    def test_config_mascara_segredo(self):
        self.pedir("/api/config", {"tts_chave": "segredo123", "temperatura": "0.3"})
        c = json.load(self.pedir("/api/config"))
        self.assertEqual(c["tts_chave"], "********")
        self.assertEqual(c["temperatura"], 0.3)
        self.pedir("/api/config", {"tts_chave": "********"})   # a máscara não pode apagar o segredo
        self.assertEqual(self.app.cfg["tts_chave"], "segredo123")

if __name__ == "__main__":
    unittest.main(verbosity=2)
