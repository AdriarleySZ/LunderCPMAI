import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lundercode.config import Config
from lundercode.curiosidade import ErroCuriosidade, MotorCuriosidade
from lundercode.estudo import ErroEstudo, MotorEstudo
from lundercode.memoria import Memoria
from lundercode.neuronios import ErroNeuronio, RedeNeuronios


class BaseRegressao(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="lunder-regressao-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.workspace = self.root / "projeto-a"
        self.workspace.mkdir()
        self.cfg = Config(self.root / "config.json")
        self.cfg.atualizar({
            "pasta_trabalho": str(self.workspace),
            "lab_pasta": "",
            "neuronios_arquivo": str(self.root / "neuronios.db"),
            "memoria_arquivo": str(self.root / "memoria.db"),
            "curiosidade_arquivo": str(self.root / "curiosidade.db"),
            "estudos_arquivo": str(self.root / "estudos.db"),
            "mente_curiosidade_ativa": True,
            "mente_curiosidade_max_dia": 8,
            "mente_estudo_limite_chamadas": 12,
        })


class TestBrainEscopoEProfundidade(BaseRegressao):
    def test_profundidade_percorre_vizinhos_em_largura(self):
        rede = RedeNeuronios(self.cfg)
        a = rede.criar({"titulo": "Âncora exclusiva", "conteudo": "Conceito central", "estado": "validado"})
        b = rede.criar({"titulo": "Vizinho intermediário", "conteudo": "Conceito intermediário", "estado": "validado"})
        c = rede.criar({"titulo": "Vizinho distante", "conteudo": "Conceito distante", "estado": "validado"})
        rede.conectar(a["id"], b["id"], justificativa="relação conceitual comprovada")
        rede.conectar(b["id"], c["id"], justificativa="dependência documentada")

        um = rede.contexto("âncora exclusiva", limite=1, profundidade=1)
        dois = rede.contexto("âncora exclusiva", limite=1, profundidade=2)
        ids_um = {x["id"] for x in um["usados"]}
        ids_dois = {x["id"] for x in dois["usados"]}
        self.assertIn(b["id"], ids_um)
        self.assertNotIn(c["id"], ids_um)
        self.assertIn(c["id"], ids_dois)

    def test_projetos_nao_vazam_nem_deduplicam_entre_si(self):
        rede = RedeNeuronios(self.cfg)
        dados = {"titulo": "Autenticação do projeto", "conteudo": "Fluxo de autenticação isolado", "estado": "validado"}
        a = rede.criar(dados)
        projeto_b = self.root / "projeto-b"
        projeto_b.mkdir()
        self.cfg.atualizar({"pasta_trabalho": str(projeto_b)})
        b = rede.criar(dados)
        self.assertNotEqual(a["id"], b["id"])
        self.assertEqual({x["id"] for x in rede.contexto("autenticação", limite=5)["usados"]}, {b["id"]})
        with self.assertRaises(ErroNeuronio):
            rede.conectar(a["id"], b["id"], justificativa="não deve atravessar projetos")

    def test_contexto_padrao_ignora_pesquisado_e_precisa_revisar(self):
        rede = RedeNeuronios(self.cfg)
        validado = rede.criar({"titulo": "Cache validado", "conteudo": "Cache confirmado", "estado": "validado"})
        pesquisado = rede.criar({"titulo": "Cache pesquisado", "conteudo": "Cache encontrado em fontes", "estado": "pesquisado"})
        revisar = rede.criar({"titulo": "Cache antigo", "conteudo": "Cache precisa ser conferido", "estado": "precisa_revisar"})
        padrao = {x["id"] for x in rede.contexto("cache", limite=10)["usados"]}
        estrito = {x["id"] for x in rede.contexto("cache", limite=10, incluir_pesquisados=False)["usados"]}
        self.assertEqual(padrao, {validado["id"], pesquisado["id"]})
        self.assertEqual(estrito, {validado["id"]})
        self.assertNotIn(revisar["id"], padrao)


class TestMemoriaIntegridade(BaseRegressao):
    def test_sha256_detecta_mudanca_com_mesmo_tamanho_e_mtime(self):
        arquivo = self.workspace / "config.txt"
        arquivo.write_text("AAAA", encoding="utf-8")
        mem = Memoria(self.cfg)
        item = mem.criar({"titulo": "Config", "conteudo": "Arquivo de configuração", "arquivos": ["config.txt"]})
        stat = arquivo.stat()
        arquivo.write_text("BBBB", encoding="utf-8")
        os.utime(arquivo, ns=(stat.st_atime_ns, stat.st_mtime_ns))
        atual = mem.obter(item["id"])
        self.assertEqual(atual["validade"], "arquivo_mudou")
        self.assertIn("SHA-256", atual["motivo_validade"])

    def test_restaurar_recupera_vigencia_e_assinaturas(self):
        arquivo = self.workspace / "dados.txt"
        arquivo.write_text("versao original", encoding="utf-8")
        mem = Memoria(self.cfg)
        item = mem.criar({"titulo": "Dados", "conteudo": "conteúdo original", "arquivos": ["dados.txt"], "vigencia_dias": 17})
        original = mem._carregar(item["id"])
        assinatura = original["hashes"]
        mem.atualizar(item["id"], {"conteudo": "conteúdo alterado", "vigencia_dias": 3})
        historico = mem.historico(item["id"])
        restaurado = mem.restaurar(historico[0]["id"])
        linha = mem._carregar(item["id"])
        self.assertEqual(restaurado["conteudo"], "conteúdo original")
        self.assertEqual(linha["vigencia_dias"], 17)
        self.assertEqual(linha["hashes"], assinatura)


class TestCuriosidadeELimites(BaseRegressao):
    def test_zero_significa_sem_limite_diario(self):
        self.cfg.atualizar({"mente_curiosidade_max_dia": 0})
        cur = MotorCuriosidade(self.cfg)
        self.assertEqual(cur.limites()["max_por_dia"], 0)
        self.assertEqual(cur.pode_executar(), (True, ""))

    def test_acoes_administrativas_nao_consumem_cota(self):
        self.cfg.atualizar({"mente_curiosidade_max_dia": 1})
        cur = MotorCuriosidade(self.cfg)
        a = cur.propor({"pergunta": "Investigar o primeiro problema do projeto"})
        cur.acao(a["id"], "aprovar")
        self.assertEqual(cur.resumo()["execucoes_hoje"], 0)
        cur.acao(a["id"], "iniciar")
        self.assertEqual(cur.resumo()["execucoes_hoje"], 1)
        self.assertFalse(cur.pode_executar()[0])

    def test_transicao_invalida_e_recusada(self):
        cur = MotorCuriosidade(self.cfg)
        a = cur.propor({"pergunta": "Investigar o segundo problema do projeto"})
        with self.assertRaises(ErroCuriosidade):
            cur.acao(a["id"], "concluir")


class TestEstudoConcorrencia(BaseRegressao):
    def test_zero_chamadas_desativa_chamadas_ao_modelo(self):
        self.cfg.atualizar({"mente_estudo_limite_chamadas": 0})
        motor = MotorEstudo(self.cfg, None, None)
        self.assertEqual(motor._limite_chamadas(), 0)

    def test_duas_inicializacoes_simultaneas_nao_abrem_dois_estudos(self):
        motor = MotorEstudo(self.cfg, None, None)
        entrou = threading.Event()
        liberar = threading.Event()
        rodando = threading.Event()
        original = motor.planejar

        def planejar_lento(*args, **kwargs):
            entrou.set()
            liberar.wait(3)
            return original(*args, **kwargs)

        def executar_lento(_id):
            rodando.set()
            liberar_worker.wait(3)

        liberar_worker = threading.Event()
        motor.planejar = planejar_lento
        motor._executar = executar_lento
        resultado = {}

        def primeira():
            resultado["primeira"] = motor.iniciar("concorrência de estudos")

        t1 = threading.Thread(target=primeira)
        t1.start()
        self.assertTrue(entrou.wait(2))
        erros = []

        def segunda():
            try:
                motor.iniciar("segundo estudo simultâneo")
            except ErroEstudo as e:
                erros.append(str(e))

        t2 = threading.Thread(target=segunda)
        t2.start()
        time.sleep(0.05)
        liberar.set()
        t1.join(3)
        t2.join(3)
        self.assertTrue(rodando.wait(2))
        self.assertEqual(len(resultado), 1)
        self.assertEqual(len(erros), 1)
        liberar_worker.set()
        motor._thread.join(3)


if __name__ == "__main__":
    unittest.main()
