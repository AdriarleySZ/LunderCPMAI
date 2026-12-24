"""Testes do Modo Empresa com dublês: nenhum OpenCode real é chamado.

O cliente falso responde JSON conforme o prompt (CEO, operações, qualidade, decisão final) e o
Laboratório falso controla o resultado da verificação. O orquestrador usado é o de verdade,
para garantir que a empresa delega a execução à infraestrutura existente com o modelo escolhido.
"""

import json
import threading
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import os as _os_9r
_os_9r.environ.setdefault("LUNDERCODE_DETECTAR_9ROUTER", "0")  # testes não dependem do que a máquina tem
from lundercode.empresa import TRANSICOES, Empresa
from lundercode.opencode import ErroOpenCode
from lundercode.orquestrador import Orquestrador
from lundercode.rh import RH
from lundercode.memoria import Memoria


class ClienteEmpresaFalso:
    """Finge o `opencode serve`: cada cargo recebe o JSON que a empresa espera."""

    def __init__(self, no_ar=True, qualidade_aprova=True):
        self.no_ar = no_ar
        self.qualidade_aprova = qualidade_aprova
        self.pasta_ativa = None
        self.chamadas = []          # (modelo, trecho do prompt)
        self._n = 0

    def saude(self, timeout=4.0):
        if not self.no_ar:
            return {"ok": False, "erro": "OpenCode não respondeu", "versao": "", "url": "", "api": ""}
        return {"ok": True, "versao": "2.1.3", "url": "http://127.0.0.1:1", "erro": "", "api": "v2"}

    def configurado(self, timeout=4.0):
        s = self.saude(timeout)
        s["provedores"] = ["opencode"] if self.no_ar else []
        return s

    def provedores(self):
        return {"providers": [{"id": "opencode", "models": {
            "deepseek-v4.1-flash-free": {"name": "DS Flash"},
            "minimax-m2.5-free": {"name": "MiniMax"},
        }}], "connected": ["opencode"]}

    def ouvir_eventos(self, ao_evento, parar, reconectar_s=2.0):
        parar.wait(0.05)            # encerra já: os testes não dependem do SSE

    def criar_sessao(self, titulo, pai=None):
        self._n += 1
        return {"id": f"sessao-{self._n}", "title": titulo}

    def enviar(self, sessao, texto, agente="", modelo="", esperar=True, timeout=600.0, sistema=""):
        if not self.no_ar:
            raise ErroOpenCode("OpenCode não respondeu")
        self.chamadas.append((modelo, texto[:200]))
        if "Você é o CEO de uma empresa" in texto:
            r = {"resultado_esperado": "objetivo cumprido e verificado",
                 "criterios_sucesso": ["funciona", "testes passam"]}
        elif "GERENTE DE OPERAÇÕES" in texto:
            r = {"tarefas": [{"titulo": "Implementar a função pedida",
                              "descricao": "escrever o código da função",
                              "cargo": "programador",
                              "criterios_aceitacao": ["a função existe", "os testes passam"]}]}
        elif "GERENTE DE QUALIDADE" in texto:
            r = {"aprovado": self.qualidade_aprova, "problemas": [], "justificativa": "tudo certo"}
        elif "Decida a entrega final" in texto:
            r = {"decisao": "aprovar", "justificativa": "evidências suficientes"}
        else:
            return {"ok": True, "resposta": "Trabalho concluído: arquivo alterado e conferido."}
        return {"ok": True, "resposta": "```json\n" + json.dumps(r) + "\n```"}

    def abortar(self, sessao):
        return True


class LaboratorioFalso:
    def __init__(self):
        self.testes_ok = True
        self.vezes = 0

    def executar_testes(self, comando=""):
        self.vezes += 1
        return {"ok": self.testes_ok, "executado": True, "comando": "python -m unittest",
                "log": "ok" if self.testes_ok else "FAIL: test_x", "total": 2,
                "falhas": 0 if self.testes_ok else 1}

    def criar_checkpoint(self, mensagem=""):
        return {"ok": True, "id": "cp-1"}

    def pasta(self):
        return Path(self._pasta)

    def _log(self, *a, **k):
        pass


class ConfigFalsa(dict):
    def get(self, chave, padrao=None):
        return super().get(chave, padrao)


def cfg_padrao(**extra):
    base = dict(empresa_ativa=True, empresa_modo_selecao="automatico",
                empresa_aprovacao_humana=False, empresa_max_correcoes=3,
                empresa_max_tarefas=6, empresa_max_substituicoes=2,
                empresa_executivos="opencode/deepseek-v4.1-flash-free",
                empresa_avaliacao_max_modelos=6,
                opencode_modelo="", opencode_agente="", opencode_senha="",
                lab_timeout_s=30, lab_max_agentes=3, lab_comando_testes="",
                lab_comandos_permitidos="", lab_checkpoints=3)
    base.update(extra)
    return ConfigFalsa(base)


class BaseEmpresa(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.pasta = Path(self.tmp.name) / "projeto"
        self.pasta.mkdir()
        self.cliente = ClienteEmpresaFalso()
        self.cfg = cfg_padrao()
        self.orq = Orquestrador(self.cfg, cliente=self.cliente)
        self.lab = LaboratorioFalso()
        self.lab._pasta = str(self.pasta)
        self.rh = RH(self.cfg, lambda: self.cliente,
                     arquivo=Path(self.tmp.name) / "rh.json")
        import lundercode.empresa as emp_mod
        self._arquivo_original = emp_mod.pasta_dados
        self.empresa = Empresa(self.cfg, self.orq, self.lab, self.rh)
        self.empresa.arquivo = Path(self.tmp.name) / "empresa.json"

    def tearDown(self):
        self.empresa.parar()
        self.orq.fechar()
        self.tmp.cleanup()

    def esperar_fim(self, segundos=30):
        fim = time.time() + segundos
        while time.time() < fim:
            th = self.empresa._thread
            if th and not th.is_alive():
                return self.empresa.projeto
            time.sleep(0.05)
        self.fail("o projeto não terminou no prazo")


class TestEmpresa(BaseEmpresa):

    def test_qualidade_nao_aprova_quando_testes_nao_executaram(self):
        self.lab.executar_testes = lambda comando="": {
            "ok": False, "executado": False, "erro": "nenhum comando de testes configurado"
        }
        veredito = self.empresa._revisar(
            {"id": "projeto-teste"},
            {"id": "t1", "titulo": "Tarefa", "descricao": "validar",
             "criterios_aceitacao": ["passa"], "resultado": "feito", "arquivos": []},
            timeout=1,
        )
        self.assertFalse(veredito["aprovado"])
        self.assertTrue(veredito["bloquear"])
        self.assertTrue(any("não foi executada" in p["descricao"] for p in veredito["problemas"]))

    def test_empresa_reutiliza_brain_para_aprendizado_validado(self):
        self.cfg["lab_pasta"] = str(self.pasta)
        self.cfg["memoria_arquivo"] = str(Path(self.tmp.name) / "memoria.db")
        memoria = Memoria(self.cfg)
        self.empresa.memoria = memoria
        projeto = {"pasta": str(self.pasta), "objetivo": "corrigir bug"}
        tarefa = {"id": "t1", "titulo": "Corrigir bug", "problemas": [
            {"descricao": "teste falhou", "evidencia": "AssertionError", "correcao": "corrigir retorno"}
        ]}
        self.empresa._registrar_aprendizado(projeto, tarefa, confirmado=True)
        resultado = memoria.listar(q="Corrigir bug", categoria="erros")
        self.assertEqual(len(resultado["itens"]), 1)
        self.assertEqual(resultado["itens"][0]["tipo"], "fato")
        self.assertIn("CORREÇÃO VALIDADA", resultado["itens"][0]["conteudo"])
        self.assertIn("corrigir retorno", memoria.contexto("corrigir bug teste falhou", limite=3)["texto"])


    def test_executivo_troca_modelo_quando_json_e_invalido(self):
        self.rh.descobrir()
        original = self.cliente.enviar
        modelos_usados = []
        def enviar(sessao, texto, agente="", modelo="", esperar=True, timeout=600.0, sistema=""):
            modelos_usados.append(modelo)
            if len(modelos_usados) == 1:
                return {"ok": True, "resposta": "isso não é JSON válido"}
            return original(sessao, texto, agente, modelo, esperar, timeout, sistema)
        self.cliente.enviar = enviar
        resultado = self.empresa._chamar_executivo_com_json(
            "ceo", "Você é o CEO de uma empresa. Responda em JSON", timeout=2, tentativas=3
        )
        self.assertTrue(resultado["json"])
        self.assertGreaterEqual(len(modelos_usados), 2)
        self.assertNotEqual(modelos_usados[0], modelos_usados[1])

    def test_recusa_sem_opencode(self):
        self.cliente.no_ar = False
        with self.assertRaises(ErroOpenCode):
            self.empresa.iniciar("Criar uma função de soma com testes", pasta=self.pasta)

    def test_recusa_desativada(self):
        self.cfg["empresa_ativa"] = False
        with self.assertRaises(ValueError):
            self.empresa.iniciar("Criar uma função de soma com testes", pasta=self.pasta)

    def test_fluxo_completo_aprovado(self):
        self.empresa.iniciar("Criar uma função de soma com testes", pasta=self.pasta)
        p = self.esperar_fim()
        self.assertEqual(p["estado"], "concluido")
        self.assertTrue(p["decisao_final"]["aprovado"])
        self.assertEqual(p["resultado_esperado"], "objetivo cumprido e verificado")
        t = p["tarefas"][0]
        self.assertEqual(t["estado"], "concluida")
        self.assertEqual(t["cargo"], "programador")
        self.assertEqual(t["papel"], "implementacao")
        self.assertTrue(t["modelo"])                    # o RH atribuiu um modelo real do catálogo
        estados = [h["para"] for h in t["historico"]]
        self.assertEqual(estados, ["planejada", "aguardando_execucao", "em_execucao",
                                   "aguardando_revisao", "aprovada", "concluida"])
        # o modelo escolhido chegou de verdade à sessão do trabalhador
        usados = {m for m, _texto in self.cliente.chamadas if m}
        self.assertIn(t["modelo"], usados)

    def test_qualidade_reprova_e_corrige(self):
        # primeira verificação falha, segunda passa
        original = self.lab.executar_testes

        def alternando(comando=""):
            r = original(comando)
            if self.lab.vezes == 1:
                r = dict(r, ok=False, falhas=1, log="FAIL: test_soma")
            return r

        self.lab.executar_testes = alternando
        self.empresa.iniciar("Criar uma função de soma com testes", pasta=self.pasta)
        p = self.esperar_fim()
        t = p["tarefas"][0]
        self.assertEqual(p["estado"], "concluido")
        self.assertEqual(t["correcoes"], 1)
        self.assertIn("em_correcao", [h["para"] for h in t["historico"]])
        self.assertIn("reprovada", [h["para"] for h in t["historico"]])
        self.assertTrue(t["problemas"])                 # evidência registrada
        self.assertGreaterEqual(self.lab.vezes, 2)      # verificação rodou de novo

    def test_limite_de_correcoes_bloqueia(self):
        self.cfg["empresa_max_correcoes"] = 1
        self.lab.testes_ok = False                      # nunca passa
        self.empresa.iniciar("Criar uma função de soma com testes", pasta=self.pasta)
        p = self.esperar_fim()
        t = p["tarefas"][0]
        self.assertEqual(t["estado"], "bloqueada")
        self.assertEqual(t["correcoes"], 1)             # respeitou o limite, sem ciclo infinito
        self.assertEqual(p["estado"], "bloqueado")

    def test_transicao_invalida_recusada(self):
        t = {"id": "t1", "titulo": "x", "estado": "concluida", "historico": []}
        with self.assertRaises(ValueError):
            self.empresa.transicionar(t, "em_execucao")
        with self.assertRaises(ValueError):
            self.empresa.transicionar({"id": "t2", "titulo": "y", "estado": "pendente",
                                       "historico": []}, "aprovada")

    def test_aprovacao_humana(self):
        self.cfg["empresa_aprovacao_humana"] = True
        self.empresa.iniciar("Criar uma função de soma com testes", pasta=self.pasta)
        fim = time.time() + 30
        while time.time() < fim and (not self.empresa.projeto
                                     or self.empresa.projeto["estado"] != "aguardando_aprovacao"):
            time.sleep(0.05)
        self.assertEqual(self.empresa.projeto["estado"], "aguardando_aprovacao")
        r = self.empresa.decidir(True, "conferido por mim")
        self.assertTrue(r["ok"])
        self.assertEqual(self.empresa.projeto["estado"], "concluido")
        self.esperar_fim()
        self.assertEqual(self.empresa.historico[0]["estado"], "concluido")

    def test_persistencia_do_historico(self):
        self.empresa.iniciar("Criar uma função de soma com testes", pasta=self.pasta)
        self.esperar_fim()
        dados = json.loads(self.empresa.arquivo.read_text(encoding="utf-8"))
        self.assertEqual(dados["historico"][0]["estado"], "concluido")
        self.assertEqual(dados["atual"]["id"], self.empresa.projeto["id"])



class TestCorrecoesDeRevisao(BaseEmpresa):
    """Regressões: início simultâneo, configuração 0, falhas de infraestrutura e cancelamento."""

    def test_inicio_simultaneo_cria_um_unico_projeto(self):
        original = self.cliente.saude

        def lenta(timeout=4.0):
            time.sleep(0.3)                     # abre a janela onde a corrida acontecia
            return original(timeout)

        self.cliente.saude = lenta
        resultados, barreira = [], threading.Barrier(4)

        def tentar():
            barreira.wait()
            try:
                self.empresa.iniciar("Criar uma função de soma com testes", pasta=self.pasta)
                resultados.append("ok")
            except ValueError as e:
                resultados.append(str(e))

        threads = [threading.Thread(target=tentar) for _ in range(4)]
        for th in threads:
            th.start()
        for th in threads:
            th.join(10)
        self.assertEqual(resultados.count("ok"), 1, resultados)
        self.assertEqual(sum("em andamento" in r for r in resultados), 3, resultados)
        self.esperar_fim()

    def test_iniciar_libera_a_reserva_quando_a_validacao_falha(self):
        with self.assertRaises(ValueError):
            self.empresa.iniciar("curto", pasta=self.pasta)
        self.assertFalse(self.empresa._iniciando)
        self.empresa.iniciar("Criar uma função de soma com testes", pasta=self.pasta)   # não ficou preso
        self.esperar_fim()

    def test_cfg_int_respeita_zero(self):
        from lundercode.empresa import _cfg_int
        self.assertEqual(_cfg_int({"k": 0}, "k", 3), 0)
        self.assertEqual(_cfg_int({}, "k", 3), 3)
        self.assertEqual(_cfg_int({"k": None}, "k", 3), 3)
        self.assertEqual(_cfg_int({"k": "abc"}, "k", 3), 3)
        self.assertEqual(_cfg_int({"k": -5}, "k", 3, minimo=0), 0)
        self.assertEqual(_cfg_int({"k": 99}, "k", 3, minimo=0, maximo=10), 10)
        self.assertEqual(_cfg_int({"k": 0}, "k", 6, minimo=1, maximo=8), 1)

    def test_zero_correcoes_bloqueia_sem_corrigir(self):
        self.cfg["empresa_max_correcoes"] = 0
        self.lab.testes_ok = False
        self.empresa.iniciar("Criar uma função de soma com testes", pasta=self.pasta)
        p = self.esperar_fim()
        t = p["tarefas"][0]
        self.assertEqual(t["estado"], "bloqueada")
        self.assertEqual(t["correcoes"], 0)             # antes o 0 virava 3 e ele corrigia 3 vezes
        self.assertNotIn("em_correcao", [h["para"] for h in t["historico"]])

    def test_cancelar_mantem_cancelado_mesmo_se_a_thread_falhar_depois(self):
        comecou, liberar = threading.Event(), threading.Event()

        def travado(p, t, timeout):
            comecou.set()
            liberar.wait(10)
            raise RuntimeError("falha depois do cancelamento")

        self.empresa._executar_e_revisar = travado
        self.empresa.iniciar("Criar uma função de soma com testes", pasta=self.pasta)
        self.assertTrue(comecou.wait(15))
        self.assertTrue(self.empresa.parar())
        # a thread antiga ainda está viva: um novo projeto precisa esperar
        with self.assertRaises(ValueError) as ctx:
            self.empresa.iniciar("Outro objetivo bem descrito", pasta=self.pasta)
        self.assertIn("encerrando", str(ctx.exception))
        liberar.set()
        p = self.esperar_fim()
        self.assertEqual(p["estado"], "cancelado")      # antes virava "falhou"
        self.assertEqual(p["erro"], "")

    def test_definir_estado_nao_pisa_em_cancelamento(self):
        p = {"estado": "cancelado"}
        self.assertFalse(self.empresa._definir_estado(p, "executando"))
        self.assertEqual(p["estado"], "cancelado")
        q = {"estado": "planejando"}
        self.assertTrue(self.empresa._definir_estado(q, "executando"))
        self.assertEqual(q["estado"], "executando")

    def test_falha_de_infraestrutura_na_execucao_nao_penaliza_o_modelo(self):
        # o Laboratório falso não é usado aqui: simula direto o ramo de falha da execução
        self.empresa._executar_no_lab = lambda p, t, timeout, extra: (
            t.__setitem__("erro", "connection refused: OpenCode caiu") or False)
        self.cfg["empresa_max_substituicoes"] = 0
        self.empresa.iniciar("Criar uma função de soma com testes", pasta=self.pasta)
        p = self.esperar_fim()
        t = p["tarefas"][0]
        uso = (self.rh.obter(t["modelo"]) or {}).get("uso_real", {}).get("programacao", {})
        self.assertEqual(uso.get("tentativas", 0), 0, uso)    # rede caiu: nenhuma nota perdida
        self.assertTrue(any("não penaliza" in e["texto"] for e in self.empresa.eventos))


class TestPersistenciaERedacao(BaseEmpresa):
    def _nova_empresa(self):
        e = Empresa(self.cfg, self.orq, self.lab, self.rh)
        return e

    def test_projeto_em_andamento_ao_reabrir_vira_interrompido(self):
        projeto = {"id": "abc123", "objetivo": "Fazer algo", "pasta": str(self.pasta), "estado": "executando",
                   "criado": 1.0, "inicio": 2.0, "fim": 0.0, "resultado_esperado": "", "criterios_sucesso": [],
                   "executivos": {}, "decisao_final": None, "erro": "",
                   "tarefas": [{"id": "t1", "titulo": "A", "estado": "em_execucao", "historico": []},
                               {"id": "t2", "titulo": "B", "estado": "concluida", "historico": []}]}
        arquivo = Path(self.tmp.name) / "empresa.json"
        arquivo.write_text(json.dumps({"historico": [], "atual": projeto}), encoding="utf-8")
        import lundercode.empresa as emp_mod
        original = emp_mod.pasta_dados
        emp_mod.pasta_dados = lambda: Path(self.tmp.name)
        try:
            e = self._nova_empresa()
        finally:
            emp_mod.pasta_dados = original
        self.assertEqual(e.historico[0]["id"], "abc123")
        self.assertEqual(e.historico[0]["estado"], "interrompido")
        self.assertEqual(e.historico[0]["concluidas"], 1)
        salvo = json.loads(arquivo.read_text(encoding="utf-8"))
        self.assertEqual(salvo["historico"][0]["estado"], "interrompido")   # fica no histórico em disco
        self.assertIsNone(salvo["atual"])                                     # e não é mais um projeto "atual"
        self.assertTrue(any(ev["tipo"] == "aviso" and "interrompido" in ev["texto"] for ev in e.eventos))
        # um novo projeto pode começar: "interrompido" não é um estado ativo
        self.assertIsNone(e.projeto)

    def test_falha_de_gravacao_gera_aviso_uma_vez(self):
        self.empresa.arquivo = Path(self.tmp.name) / "nao-e-pasta" / "empresa.json"
        (Path(self.tmp.name) / "nao-e-pasta").write_text("arquivo no lugar da pasta", encoding="utf-8")
        self.assertFalse(self.empresa._salvar())
        self.assertFalse(self.empresa._salvar())
        avisos = [ev for ev in self.empresa.eventos if "não consegui salvar" in ev["texto"]]
        self.assertEqual(len(avisos), 1)
        (Path(self.tmp.name) / "nao-e-pasta").unlink()
        self.assertTrue(self.empresa._salvar())
        self.assertTrue(any("voltou a funcionar" in ev["texto"] for ev in self.empresa.eventos))

    def test_erro_inesperado_nao_grava_senha(self):
        self.cfg["opencode_senha"] = "senha-super-secreta"
        def explode(*a, **k):
            raise RuntimeError("falhou com senha-super-secreta no meio")
        self.empresa._chamar_executivo_com_json = explode
        self.empresa.iniciar("Criar uma função de soma com testes", pasta=self.pasta)
        p = self.esperar_fim()
        self.assertEqual(p["estado"], "falhou")
        self.assertNotIn("senha-super-secreta", p["erro"])
        self.assertNotIn("senha-super-secreta", json.dumps(self.empresa.resumo()))


if __name__ == "__main__":
    unittest.main()
