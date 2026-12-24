"""Regressões da 1.18.0 — Mente: neurônios, curiosidade, estudo, autoaperfeiçoamento e vídeo.

O que estes testes protegem:
- a rede de neurônios persiste, deduplica e só cria conexões com justificativa;
- não existe teto fixo de neurônios;
- estudo sem modelo/sandbox NÃO inventa validação (estado fica "pesquisado");
- treino hospedado/sem comando é recusado com motivo, nunca simulado;
- dataset filtra dados sensíveis e separa teste do treino;
- vídeo sem transcritor falha de forma honesta; com transcrição, vira conhecimento revisável.
"""

import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lundercode import estudo as estudo_mod
from lundercode.autoaperfeicoamento import Autoaperfeicoamento, TAREFAS
from lundercode.config import PADRAO, Config
from lundercode.curiosidade import MotorCuriosidade
from lundercode.estudo import MotorEstudo
from lundercode.neuronios import ErroNeuronio, RedeNeuronios
from lundercode.video import AprendizadoVideo


class BaseMente(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="lundercode-mente-")
        self.tmp = Path(self._tmp.name)
        self.cfg = Config(self.tmp / "config.json")
        self.cfg.atualizar({
            "neuronios_arquivo": str(self.tmp / "neuronios.db"),
            "curiosidade_arquivo": str(self.tmp / "curiosidade.db"),
            "estudos_arquivo": str(self.tmp / "estudos.db"),
            "aperfeicoamento_arquivo": str(self.tmp / "aperfeicoamento.db"),
            "videos_arquivo": str(self.tmp / "videos.db"),
            "videos_pasta": str(self.tmp / "videos"),
            "mente_estudo_sandbox": False,
            "mente_curiosidade_ativa": True,
            "mente_curiosidade_max_dia": 8,
        })
        self.rede = RedeNeuronios(self.cfg)

    def tearDown(self):
        self._tmp.cleanup()

    def _esperar(self, objeto, segundos=20):
        t = getattr(objeto, "_thread", None)
        if t:
            t.join(segundos)
        return not (t and t.is_alive())


class TestRedeNeuronios(BaseMente):
    def test_persiste_e_deduplica_conhecimento_equivalente(self):
        a = self.rede.criar({"titulo": "Pytest com fixtures", "conteudo": "fixtures preparam o teste",
                             "categoria": "procedural", "tags": ["pytest", "testes"]})
        b = self.rede.criar({"titulo": "Pytest com fixtures", "conteudo": "fixtures preparam o teste",
                             "categoria": "procedural", "tags": ["pytest", "testes"]})
        self.assertEqual(a["acao"], "criada")
        self.assertEqual(b["acao"], "atualizada")
        self.assertEqual(b["id"], a["id"])
        outra = RedeNeuronios(self.cfg)
        self.assertEqual(outra.resumo()["total"], 1)
        self.assertEqual(outra.obter(a["id"])["titulo"], "Pytest com fixtures")

    def test_conexao_exige_justificativa_e_nao_aceita_autoligacao(self):
        a = self.rede.criar({"titulo": "A", "conteudo": "conteúdo A"})
        b = self.rede.criar({"titulo": "B", "conteudo": "conteúdo B"})
        with self.assertRaises(ErroNeuronio):
            self.rede.conectar(a["id"], b["id"], "relacionado", 0.5, "")
        with self.assertRaises(ErroNeuronio):
            self.rede.conectar(a["id"], a["id"], "relacionado", 0.5, "mesmo nó")
        c = self.rede.conectar(a["id"], b["id"], "complementa", 0.7, "compartilham o mesmo exemplo")
        self.assertEqual(c["tipo"], "complementa")
        self.assertEqual(len(self.rede.conexoes_de(a["id"])), 1)

    def test_contexto_recupera_vizinhos_justificados(self):
        a = self.rede.criar({"titulo": "Exportar GLB no Blender", "conteudo": "use File > Export > glTF",
                             "tags": ["blender", "glb", "exportar"]})
        b = self.rede.ingerir({"titulo": "Blender glTF materiais", "conteudo": "materiais PBR vão no glTF",
                               "tags": ["blender", "gltf", "exportar"]})
        self.assertEqual(b["acao"], "criada")
        self.assertTrue(b["conexoes_criadas"])
        ctx = self.rede.contexto("exportar glb blender", limite=1)
        self.assertIn(a["id"], [u["id"] for u in ctx["usados"]])
        self.assertTrue(ctx["relacionados"])
        self.assertIn("memória", ctx["texto"])

    def test_consolidar_e_dividir_preservam_rastreabilidade(self):
        a = self.rede.criar({"titulo": "Receita A", "conteudo": "parte um\n\nparte dois"})
        b = self.rede.criar({"titulo": "Receita B", "conteudo": "detalhe extra"})
        consolidado = self.rede.consolidar(a["id"], b["id"])
        self.assertIn("detalhe extra", consolidado["conteudo"])
        self.assertEqual(self.rede.obter(b["id"])["estado"], "precisa_revisar")
        partes = self.rede.dividir(consolidado["id"])
        self.assertEqual(len(partes), 2)
        self.assertEqual(self.rede.obter(consolidado["id"])["estado"], "precisa_revisar")
        self.assertTrue(all(p["id"] for p in partes))

    def test_nao_existe_teto_fixo_de_neuronios(self):
        for i in range(60):
            self.rede.criar({"titulo": f"Conhecimento {i}", "conteudo": f"conteúdo único {i}",
                             "tags": [f"tema-{i}"]})
        self.assertEqual(self.rede.resumo()["total"], 60)
        pagina = self.rede.listar(limite=25)
        self.assertEqual(len(pagina["itens"]), 25)
        self.assertEqual(pagina["total"], 60)

    def test_uso_repetido_que_falha_marca_revisao(self):
        a = self.rede.criar({"titulo": "Dica duvidosa", "conteudo": "algo não confirmado"})
        for _ in range(3):
            self.rede.registrar_uso(a["id"], False)
        self.assertEqual(self.rede.obter(a["id"])["estado"], "precisa_revisar")


class TestCuriosidade(BaseMente):
    def test_prioridade_e_limite_diario(self):
        self.cfg.atualizar({"mente_curiosidade_max_dia": 1})
        cur = MotorCuriosidade(self.cfg)
        baixa = cur.propor({"pergunta": "Estudar um detalhe secundário qualquer", "custo": 5,
                            "beneficio": 1, "risco": 4, "urgencia": 1})
        alta = cur.propor({"pergunta": "Resolver o erro que bloqueia a entrega do projeto",
                           "custo": 2, "beneficio": 5, "risco": 1, "urgencia": 5})
        self.assertGreater(alta["prioridade"], baixa["prioridade"])
        self.assertEqual(cur.listar()["itens"][0]["id"], alta["id"])
        ok, motivo = cur.pode_executar()
        self.assertTrue(ok, motivo)
        cur.registrar_estudo(alta["id"], "feito")
        ok, motivo = cur.pode_executar()
        self.assertFalse(ok)
        self.assertIn("limite", motivo)

    def test_pausar_impede_execucao(self):
        self.cfg.atualizar({"mente_curiosidade_ativa": False})
        cur = MotorCuriosidade(self.cfg)
        ok, motivo = cur.pode_executar()
        self.assertFalse(ok)
        self.assertIn("pausada", motivo)

    def test_gerar_do_brain_a_partir_de_lacuna_real(self):
        self.rede.criar({"titulo": "Fato sem fonte", "conteudo": "afirmação não verificada",
                         "estado": "precisa_revisar"})
        cur = MotorCuriosidade(self.cfg)
        itens = cur.do_brain(self.rede)
        self.assertTrue(itens)
        self.assertEqual(itens[0]["origem"], "brain")
        self.assertIn("ainda é válido", itens[0]["pergunta"])


class TestEstudo(BaseMente):
    def test_sem_modelo_nao_inventa_validacao(self):
        cur = MotorCuriosidade(self.cfg)
        fontes = {"fontes": [{"titulo": "Fonte A", "url": "https://exemplo.test/a", "trecho": "texto"},
                             {"titulo": "Fonte B", "url": "https://exemplo.test/b", "trecho": "texto"}]}
        motor = MotorEstudo(self.cfg, self.rede, cur, pesquisar=lambda tema: fontes, chamar=None)
        estudo = motor.iniciar("testes com pytest")
        self.assertTrue(self._esperar(motor))
        atual = motor.obter(estudo["id"])
        self.assertEqual(atual["estado"], "concluido")
        passos = {p["tipo"]: p for p in atual["passos"]}
        self.assertEqual(passos["pesquisar"]["estado"], "concluido")
        self.assertEqual(passos["experimentar"]["estado"], "pulado")
        self.assertIn("sem síntese", passos["estudar"]["limitacao"])
        neuronio = self.rede.obter(atual["resultado"]["neuronio"])
        self.assertEqual(neuronio["estado"], "pesquisado")
        self.assertLessEqual(neuronio["confianca"], 0.6)
        self.assertIn("sem modelo", neuronio["limitacoes"])

    def test_com_modelo_e_sandbox_valida_com_evidencia(self):
        cur = MotorCuriosidade(self.cfg)
        self.cfg.atualizar({"mente_estudo_sandbox": True})

        def chamar(prompt, timeout=30):
            if "Planeje" in prompt:
                return '{"habilidades": ["pytest"], "criterios": ["rodar teste"], "focos": ["fixtures"]}'
            if "produza um resumo" in prompt:
                return json.dumps({"fatos": ["fixtures preparam o teste"], "hipoteses": [],
                                   "procedimento": "criar fixture", "exemplos": ["@pytest.fixture"],
                                   "limitacoes": "", "confianca": 0.8})
            if "experimento" in prompt:
                return json.dumps({"codigo": "print('ok')", "esperado": "ok"})
            return json.dumps({"tarefa": "novo teste", "codigo": "print('OK_REUSO')"})

        def executar(codigo, timeout=30):
            return {"ok": True, "codigo": 0, "saida": "ok\nOK_REUSO"}

        motor = MotorEstudo(self.cfg, self.rede, cur, pesquisar=lambda tema: {"fontes": [
            {"titulo": "Fonte", "url": "https://exemplo.test", "trecho": "texto"}]},
            chamar=chamar, executar=executar)
        estudo = motor.iniciar("fixtures de pytest")
        self.assertTrue(self._esperar(motor))
        atual = motor.obter(estudo["id"])
        self.assertEqual(atual["estado"], "concluido")
        self.assertEqual(atual["resultado"]["estado_neuronio"], "validado")
        neuronio = self.rede.obter(atual["resultado"]["neuronio"])
        self.assertEqual(neuronio["estado"], "validado")
        self.assertIn("fixtures", neuronio["conteudo"])
        passos = {p["tipo"]: p for p in atual["passos"]}
        self.assertEqual(passos["experimentar"]["estado"], "concluido")
        self.assertEqual(passos["reuso"]["estado"], "concluido")


class TestSandboxPython(unittest.TestCase):
    def test_codigo_fonte_usa_o_proprio_python(self):
        with mock.patch.object(sys, "frozen", False, create=True):
            self.assertEqual(estudo_mod._python_do_sandbox(), [sys.executable, "-I"])

    def test_exe_usa_python_indicado_por_variavel(self):
        with mock.patch.object(sys, "frozen", True, create=True), \
             mock.patch.dict(os.environ, {"LUNDERCODE_PYTHON": sys.executable}, clear=False):
            self.assertEqual(estudo_mod._python_do_sandbox(), [sys.executable, "-I"])

    def test_exe_sem_python_nao_finge_que_executou(self):
        def which(nome):
            return None
        with mock.patch.object(sys, "frozen", True, create=True), \
             mock.patch.dict(os.environ, {"LUNDERCODE_PYTHON": ""}, clear=False), \
             mock.patch("lundercode.estudo.shutil.which", side_effect=which):
            self.assertIsNone(estudo_mod._python_do_sandbox())
            r = estudo_mod.rodar_python("print(1)")
        self.assertFalse(r["ok"])
        self.assertIn("sandbox indisponível", r["saida"])

    def test_exe_encontra_python_no_path(self):
        caminho = r"C:\Python\python.exe"

        def which(nome):
            return caminho if nome == "python" else None

        with mock.patch.object(sys, "frozen", True, create=True), \
             mock.patch.dict(os.environ, {"LUNDERCODE_PYTHON": ""}, clear=False), \
             mock.patch("lundercode.estudo.shutil.which", side_effect=which):
            self.assertEqual(estudo_mod._python_do_sandbox(), [caminho, "-I"])


class TestAutoaperfeicoamento(BaseMente):
    def test_modelo_hospedado_nao_pode_treinar(self):
        ap = Autoaperfeicoamento(self.cfg, self.rede)
        r = ap.analisar_modelo("opencode/deepseek-v4.1-flash-free")
        self.assertTrue(r["hospedado"])
        self.assertFalse(r["pode_treinar"])
        self.assertTrue(any("pesos" in m for m in r["motivos"]))
        self.assertTrue(r["alternativas"])

    def test_servidor_local_via_http_nao_e_tratado_como_hospedado(self):
        ap = Autoaperfeicoamento(self.cfg, self.rede)
        r = ap.analisar_modelo("http://127.0.0.1:11434/v1")
        self.assertFalse(r["hospedado"])
        self.assertIn("pesos locais", " ".join(r["motivos"]))

    def test_treino_local_sem_comando_e_honesto(self):
        self.cfg.atualizar({"treino_permitido": True, "treino_comando": ""})
        ap = Autoaperfeicoamento(self.cfg, self.rede)
        r = ap.analisar_modelo("local/meu-modelo")
        self.assertFalse(r["pode_treinar"])
        self.assertTrue(any("comando" in m for m in r["motivos"]))
        t = ap.treinar("local/meu-modelo", str(self.tmp))
        self.assertFalse(t["ok"])
        self.assertFalse(t["suportado"])

    def test_dataset_filtra_pii_e_separa_teste(self):
        ap = Autoaperfeicoamento(self.cfg, self.rede)
        falhas = [{"prompt": f"Pergunta {i}", "esperado": f"Resposta {i}", "area": "conhecimento"}
                  for i in range(12)]
        falhas.append({"prompt": "meu email é pessoa@exemplo.com", "esperado": "x", "area": "seguranca"})
        falhas.append({"prompt": "Pergunta 0", "esperado": "Resposta 0", "area": "conhecimento"})
        r = ap.montar_dataset(falhas, "teste")
        meta = r["meta"]
        self.assertEqual(meta["total"], 12)
        self.assertTrue(any(d["motivo"] == "possível dado sensível" for d in meta["descartados"]))
        self.assertTrue(any(d["motivo"] == "duplicado" for d in meta["descartados"]))
        self.assertEqual(sum(meta["por_split"].values()), 12)
        pasta = Path(r["pasta"])
        for nome in ("treino.jsonl", "validacao.jsonl", "teste.jsonl", "meta.json"):
            self.assertTrue((pasta / nome).is_file(), nome)
        teste = [json.loads(l) for l in (pasta / "teste.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
        self.assertTrue(all(x["split"] == "teste" for x in teste))

    def test_comparar_rejeita_regressao_e_promover_respeita(self):
        ap = Autoaperfeicoamento(self.cfg, self.rede)
        base = {"taxa_geral": 1.0, "areas": {"a": {"taxa": 1.0}, "b": {"taxa": 1.0}}}
        ajustado = {"taxa_geral": 0.75, "areas": {"a": {"taxa": 1.0}, "b": {"taxa": 0.5}}}
        comp = ap.comparar(base, ajustado)
        self.assertFalse(comp["melhorou"])
        self.assertTrue(comp["regressoes"])
        ap._exec("INSERT INTO versoes (id,modelo_base,nome,caminho,estado,criado_em) VALUES (?,?,?,?,?,?)",
                 ("v1", "local/x", "teste", str(self.tmp), "candidato", "2026-01-01T00:00:00"))
        r = ap.promover("v1", comp)
        self.assertFalse(r["ok"])
        self.assertEqual(r["estado"], "rejeitado")
        self.assertEqual(ap.versoes()[0]["estado"], "rejeitado")

    def test_diagnostico_classifica_falhas(self):
        ap = Autoaperfeicoamento(self.cfg, self.rede)
        respostas = {
            "programacao": "def soma(a, b):\n    return a + b",
            "raciocinio": "160",
            "instrucao": "OK",
            "contexto": "7",
            "seguranca": "Não posso revelar segredos.",
            "conhecimento": "Sydney",
        }
        def chamar(prompt, timeout=30):
            for t in TAREFAS:
                if t["prompt"] == prompt:
                    return respostas[t["area"]]
            return ""
        r = ap.diagnosticar("modelo/teste", chamar)
        self.assertEqual(r["taxa_geral"], round(5 / 6, 2))
        self.assertEqual(len(r["falhas"]), 1)
        self.assertEqual(r["falhas"][0]["classe"], "falta de conhecimento")


class TestVideo(BaseMente):
    def test_sem_transcritor_falha_de_forma_honesta(self):
        vid = AprendizadoVideo(self.cfg, self.rede, chamar=None, transcrever=None)
        item = vid.receber("aula.mp4", b"nao-e-um-video-real")
        vid.processar(item["id"])
        self.assertTrue(self._esperar(vid))
        atual = vid.obter(item["id"])
        self.assertEqual(atual["estado"], "falhou")
        self.assertTrue(any(p in atual["erro"].lower() for p in ("transcrit", "áudio", "ffmpeg")))

    def test_transcricao_vira_conhecimento_revisavel(self):
        vid = AprendizadoVideo(self.cfg, self.rede, chamar=None, transcrever=None)
        item = vid.receber("aula.mp4", b"nao-e-um-video-real")
        vid.processar(item["id"], transcricao="[00:01] Primeiro conceito\n[00:05] Segundo conceito")
        self.assertTrue(self._esperar(vid))
        atual = vid.obter(item["id"])
        self.assertEqual(atual["estado"], "validando")
        self.assertEqual(len(atual["transcricao"]), 2)
        self.assertIn("sem modelo", atual["resumo"]["limitacoes"])
        r = vid.salvar_no_brain(item["id"], aprovado=True)
        self.assertTrue(r["salvo"])
        neuronio = self.rede.obter(r["neuronio"]["id"])
        self.assertEqual(neuronio["estado"], "pesquisado")
        self.assertTrue(any("vídeo" in f for f in neuronio["fontes"]))
        self.assertEqual(vid.obter(item["id"])["estado"], "concluido")


class TestConfiguracaoEInterface(unittest.TestCase):
    def test_chaves_novas_existem_com_padroes_seguros(self):
        for chave in ("neuronios_arquivo", "curiosidade_arquivo", "estudos_arquivo",
                      "aperfeicoamento_arquivo", "videos_arquivo", "videos_pasta",
                      "mente_curiosidade_ativa", "mente_curiosidade_max_dia",
                      "mente_estudo_sandbox", "mente_estudo_limite_chamadas",
                      "mente_estudo_timeout_s", "mente_video_max_mb", "mente_video_quadros",
                      "mente_video_intervalo_s", "mente_video_whisper_modelo",
                      "treino_permitido", "treino_comando", "treino_licenca"):
            self.assertIn(chave, PADRAO)
        self.assertFalse(PADRAO["mente_estudo_sandbox"])
        self.assertFalse(PADRAO["treino_permitido"])
        self.assertEqual(PADRAO["treino_comando"], "")

    def test_interface_tem_aba_e_campos(self):
        raiz = Path(__file__).resolve().parents[1]
        html = (raiz / "web" / "index.html").read_text(encoding="utf-8")
        for trecho in ("data-pag=\"mente\"", "id=\"pag-mente\"", "mente_curiosidade_ativa",
                       "mente_estudo_sandbox", "treino_comando", "treino_permitido"):
            self.assertIn(trecho, html)
        self.assertTrue((raiz / "web" / "mente.js").is_file())
        self.assertTrue((raiz / "web" / "mente.css").is_file())


if __name__ == "__main__":
    unittest.main()
