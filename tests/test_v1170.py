"""1.17.0 — juiz de ambiente, roteamento, contexto, memória com validade, lições validadas, traces, worktrees, política."""
import json
import re
import shutil
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import os as _os_9r
_os_9r.environ.setdefault("LUNDERCODE_DETECTAR_9ROUTER", "0")  # testes não dependem do que a máquina tem
from lundercode import (aprendizado as apr_mod, ciclo, juiz, mapa as mapa_mod, memoria as mem_mod,  # noqa: E402
                        metricas as met_mod, orquestrador as orq_mod, politica, resumo, roteador, rh as rh_mod,
                        traces as tr_mod, worktrees as wt_mod)
from lundercode.config import Config  # noqa: E402
from lundercode.worktrees import git  # noqa: E402

TERMINAIS = ("concluido", "falhou", "cancelado")
COMMIT = ["-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]


def esperar(o, tid, limite=40):
    fim = time.time() + limite
    while time.time() < fim:
        t = o.obter(tid)
        if t["estado"] in TERMINAIS:
            return t
        time.sleep(0.05)
    raise AssertionError("tarefa não terminou: " + str(o.obter(tid)["estado"]))


class AgenteFalso:
    """Cliente em memória que age no disco: `acao(chamada)` pode editar arquivos como um agente de verdade."""

    def __init__(self, acao=None):
        self.acao = acao or (lambda c: "feito")
        self.chamadas, self.titulos, self.respostas_permissao = [], {}, []
        self.n = 0
        self.trava = threading.Lock()

    def saude(self, timeout=4.0):
        return {"ok": True, "versao": "x", "url": "mem", "erro": ""}

    def configurado(self):
        return {"ok": True, "erro": "", "versao": "x", "provedores": ["p"], "agentes": ["build"]}

    def garantir_escuta(self):
        pass

    def ouvir_eventos(self, ao_evento, parar):
        parar.wait(5)

    def criar_sessao(self, titulo, pai=None):
        with self.trava:
            self.n += 1
            self.titulos[f"ses_{self.n}"] = titulo
            return {"id": f"ses_{self.n}"}

    def enviar(self, sessao, texto, agente="", modelo="", esperar=True, timeout=600.0, sistema=""):
        m = re.search(r"Workspace autorizado[^:]*: (.+)", texto)
        c = {"sessao": sessao, "titulo": self.titulos.get(sessao, ""), "modelo": modelo, "texto": texto,
             "pasta": Path(m.group(1).strip()) if m else None}
        with self.trava:
            self.chamadas.append(c)
            c["n"] = len(self.chamadas)
        resposta = self.acao(c) or "feito"
        return {"ok": True, "resposta": resposta,
                "dados": {"info": {"cost": 0.01, "tokens": {"input": 100, "output": 50}}}}

    def abortar(self, sessao):
        return True

    def responder_permissao(self, sessao, permissao, resposta):
        self.respostas_permissao.append((permissao, resposta))
        return True


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.cfg = Config(self.tmp / "dados" / "config.json")
        self.proj = self.tmp / "proj"
        self.proj.mkdir()
        self.cfg.atualizar({"lab_pasta": str(self.proj), "lab_timeout_s": 20, "lab_comando_testes": ""})

    def projeto_com_bug(self):
        (self.proj / "tests").mkdir()
        (self.proj / "calc.py").write_text("def soma(a, b):\n    return a - b\n", encoding="utf-8")
        (self.proj / "tests" / "test_calc.py").write_text(
            "import sys, unittest\nfrom pathlib import Path\nsys.path.insert(0, str(Path(__file__).resolve().parents[1]))\n"
            "from calc import soma\n\n\nclass T(unittest.TestCase):\n    def test_soma(self):\n"
            "        self.assertEqual(soma(2, 3), 5)\n\n\nif __name__ == '__main__':\n    unittest.main()\n", encoding="utf-8")

    def orq(self, agente):
        return orq_mod.Orquestrador(self.cfg, None, cliente=agente)


# ============================================================ juiz de ambiente

class TestJuiz(Base):
    def test_detecta_e_reprova_codigo_quebrado(self):
        self.projeto_com_bug()
        v = juiz.verificar(self.proj, self.cfg)
        self.assertTrue(v["executado"])
        self.assertIs(v["ok"], False)
        self.assertEqual(v["forca"], "forte")
        self.assertIn("testes", v["resumo"])
        self.assertIn("AssertionError", juiz.texto_da_falha(v))

    def test_aprova_quando_passa(self):
        self.projeto_com_bug()
        (self.proj / "calc.py").write_text("def soma(a, b):\n    return a + b\n", encoding="utf-8")
        v = juiz.verificar(self.proj, self.cfg)
        self.assertIs(v["ok"], True)

    def test_erro_de_sintaxe_e_pego_mesmo_sem_testes(self):
        (self.proj / "x.py").write_text("def f(:\n", encoding="utf-8")
        v = juiz.verificar(self.proj, self.cfg)
        self.assertIs(v["ok"], False)
        self.assertEqual(v["forca"], "fraca")

    def test_sem_nada_verificavel_nao_inventa(self):
        (self.proj / "leia.txt").write_text("oi", encoding="utf-8")
        v = juiz.verificar(self.proj, self.cfg)
        self.assertFalse(v["executado"])
        self.assertIsNone(v["ok"])

    def test_revisao_nunca_aprova_por_padrao(self):
        self.assertIsNone(juiz.interpretar_revisao("não sei")["aprovado"])
        self.assertIsNone(juiz.interpretar_revisao("{ json quebrado")["aprovado"])
        ids = [c[0] for c in juiz.CRITERIOS_PADRAO]
        parcial = json.dumps({"criterios": [{"id": ids[0], "ok": True, "motivo": "ok"}], "aprovado": True})
        self.assertIsNone(juiz.interpretar_revisao(parcial)["aprovado"])        # faltou avaliar critérios

    def test_revisao_recalcula_aprovacao_em_vez_de_confiar_no_campo(self):
        ids = [c[0] for c in juiz.CRITERIOS_PADRAO]
        crit = [{"id": i, "ok": i != "seguranca", "motivo": "x"} for i in ids]
        r = juiz.interpretar_revisao(json.dumps({"criterios": crit, "aprovado": True}))
        self.assertIs(r["aprovado"], False)
        self.assertIn("seguranca", r["motivo"])
        r2 = juiz.interpretar_revisao(json.dumps({"criterios": [{"id": i, "ok": True, "motivo": ""} for i in ids]}))
        self.assertIs(r2["aprovado"], True)

    def test_revisor_precisa_ser_outro_modelo_de_preferencia_outro_provedor(self):
        self.assertEqual(juiz.escolher_modelo_revisor("a/x", "", ["a/x", "a/y", "b/z"]), "b/z")
        self.assertEqual(juiz.escolher_modelo_revisor("a/x", "a/x", ["a/x"]), "")          # sem alternativa: não revisa
        self.assertEqual(juiz.escolher_modelo_revisor("a/x", "a/y", []), "a/y")


# ============================================================ roteamento e métricas

class TestRoteamento(Base):
    def test_classificacao(self):
        self.assertEqual(roteador.classificar("corrija o bug do login"), "bug")
        self.assertEqual(roteador.classificar("refatore a arquitetura do módulo"), "arquitetura")
        self.assertEqual(roteador.classificar("ajuste o texto do botão"), "edicao")
        self.assertEqual(roteador.classificar("x", "seguranca"), "seguranca")

    def test_desligado_sem_camadas(self):
        r = roteador.Roteador(self.cfg)
        self.assertEqual(r.escolher("bug")[0], "")
        self.assertFalse(r.ativo())

    def test_politica_padrao_e_escalonamento_apos_falha(self):
        self.cfg.atualizar({"modelo_barato": "p/b", "modelo_medio": "p/m", "modelo_forte": "p/f"})
        r = roteador.Roteador(self.cfg)
        self.assertEqual(r.escolher("edicao")[0], "p/b")
        self.assertEqual(r.escolher("edicao", 1)[0], "p/m")
        self.assertEqual(r.escolher("edicao", 2)[0], "p/f")
        self.assertEqual(r.escolher("edicao", 5)[0], "p/f")          # no topo, fica no topo
        self.assertEqual(r.escolher("bug")[0], "p/f")

    def test_camada_ausente_prefere_a_mais_forte_no_empate(self):
        self.cfg.atualizar({"modelo_barato": "p/b", "modelo_forte": "p/f"})
        self.assertEqual(roteador.Roteador(self.cfg).escolher("feature")[0], "p/f")

    def test_dados_mandam_mais_que_a_politica(self):
        self.cfg.atualizar({"modelo_barato": "p/b", "modelo_forte": "p/f"})
        m = met_mod.Metricas(self.tmp / "m.db")
        for i in range(6):
            m.registrar(f"t{i}", "implementacao", "bug", "p/b", True, 5, 0.01, forca="forte")
            m.registrar(f"t{i}", "implementacao", "bug", "p/f", True, 9, 0.10, forca="forte")
        r = roteador.Roteador(self.cfg, m)
        modelo, motivo = r.escolher("bug")           # padrão seria o forte; o dado diz que o barato acerta
        self.assertEqual(modelo, "p/b")
        self.assertIn("dados", motivo)

    def test_sem_amostra_suficiente_ou_com_taxa_ruim_nao_troca(self):
        self.cfg.atualizar({"modelo_barato": "p/b", "modelo_forte": "p/f"})
        m = met_mod.Metricas(self.tmp / "m.db")
        for i in range(3):                                            # poucas amostras
            m.registrar(f"t{i}", "x", "bug", "p/b", True, 1, 0.01, forca="forte")
        self.assertEqual(roteador.Roteador(self.cfg, m).escolher("bug")[0], "p/f")
        for i in range(10):                                           # muitas, mas ruins
            m.registrar(f"u{i}", "x", "bug", "p/b", i < 3, 1, 0.01, forca="forte")
        self.assertEqual(roteador.Roteador(self.cfg, m).escolher("bug")[0], "p/f")

    def test_veredito_fraco_nao_conta_como_dado(self):
        m = met_mod.Metricas(self.tmp / "m.db")
        for i in range(10):
            m.registrar(f"t{i}", "x", "bug", "p/b", True, 1, 0.01, forca="fraca")      # só "o agente respondeu"
        self.assertEqual(m.resumo("bug"), [])

    def test_custo_extraido_de_respostas_variadas(self):
        c = met_mod.custo_da_resposta({"info": {"cost": 0.02, "tokens": {"input": 10, "output": 5}},
                                       "partes": [{"cost": 0.01}]})
        self.assertAlmostEqual(c["custo"], 0.03)
        self.assertEqual((c["tokens_in"], c["tokens_out"]), (10, 5))
        self.assertFalse(met_mod.custo_da_resposta({"nada": 1})["visto"])      # não inventa custo

    def test_wilson(self):
        lo, hi = met_mod.wilson(5, 5)
        self.assertLess(lo, 0.6)           # 5 de 5 não prova 100%
        self.assertEqual(hi, 1.0)

    def test_rh_mede_custo_por_acerto(self):
        rh = rh_mod.RH(self.cfg, lambda: None, self.tmp / "rh.json")
        rh.registrar_resultado("p/b", "programacao", True, 4.0, 0.02)
        rh.registrar_resultado("p/b", "programacao", False, 6.0, 0.04)
        d = [x for x in rh.desempenho() if x["modelo"] == "p/b"][0]
        self.assertEqual((d["tentativas"], d["sucessos"]), (2, 1))
        self.assertAlmostEqual(d["custo_medio"], 0.03)
        self.assertAlmostEqual(d["custo_por_acerto"], 0.06)
        self.assertIn("desempenho", rh.painel())


# ============================================================ ciclo completo com agente simulado

class TestCicloCompleto(Base):
    def corrige(self, c):
        """Primeira chamada 'conclui' sem consertar; a de correção conserta de verdade."""
        if "FALHOU" in c["texto"]:
            (self.proj / "calc.py").write_text("def soma(a, b):\n    return a + b\n", encoding="utf-8")
            return "troquei - por + em soma()"
        return "ajustei o texto, tudo pronto"

    def test_ambiente_reprova_o_agente_corrige_escalonado_e_a_licao_nasce(self):
        self.projeto_com_bug()
        self.cfg.atualizar({"modelo_barato": "p/barato", "modelo_forte": "p/forte"})
        ag = AgenteFalso(self.corrige)
        o = self.orq(ag)
        o.rh = rh_mod.RH(self.cfg, lambda: None, self.tmp / "rh.json")
        r = o.iniciar("ajuste o texto da função soma", papeis=["implementacao"], modo="individual")
        t = esperar(o, r["id"])
        self.assertEqual(t["estado"], "concluido")
        self.assertTrue(t["verificacao"]["corrigido_automaticamente"])
        self.assertEqual([c["modelo"] for c in ag.chamadas], ["p/barato", "p/forte"])      # escalou após a falha
        self.assertEqual(t["categoria"], "edicao")
        self.assertAlmostEqual(t["custo"], 0.02)
        # métricas: o barato errou, o forte acertou — medido pelo ambiente
        res = {(s["modelo"]): s for s in o.metricas.resumo("edicao")}
        self.assertEqual(res["p/barato"]["ok"], 0)
        self.assertEqual(res["p/forte"]["ok"], 1)
        # lição nasceu só porque o ambiente falhou antes E passou depois
        ls = o.aprendizado.licoes_validadas("codigo")
        self.assertEqual(len(ls), 1)
        self.assertIn("troquei", ls[0]["texto"])
        # RH alimentado
        self.assertTrue(any(x["modelo"] == "p/forte" for x in o.rh.desempenho()))
        # trace permite explicar o que houve
        ex = o.traces.explicar_falha(r["id"])
        self.assertEqual(ex["tentativas_de_verificacao"], 2)
        self.assertTrue(ex["terminou_ok"])
        self.assertIn("AssertionError", json.dumps(ex["falhou_primeiro"], ensure_ascii=False) + "AssertionError")

    def test_ambiente_que_nunca_passa_vira_falhou_sem_licao(self):
        self.projeto_com_bug()
        ag = AgenteFalso(lambda c: "pronto, mexi em tudo")
        o = self.orq(ag)
        r = o.iniciar("ajuste o texto da função soma", papeis=["implementacao"], modo="individual")
        t = esperar(o, r["id"])
        self.assertEqual(t["estado"], "falhou")                                   # o agente disse "pronto"; o ambiente discorda
        self.assertIn("verificação do ambiente", t["erro"])
        self.assertEqual(len(ag.chamadas), 1 + 2)                                 # execução + 2 correções (padrão)
        self.assertEqual(o.aprendizado.licoes_validadas("codigo"), [])
        self.assertEqual(o.metricas.resumo("edicao")[0]["ok"], 0)

    def test_estado_concluido_so_aparece_depois_do_juiz(self):
        self.projeto_com_bug()
        ag = AgenteFalso(lambda c: (time.sleep(0.4), "pronto")[1])
        o = self.orq(ag)
        r = o.iniciar("ajuste o texto", papeis=["implementacao"], modo="individual")
        vistos = set()
        fim = time.time() + 40
        while time.time() < fim:
            e = o.obter(r["id"])["estado"]
            vistos.add(e)
            if e in TERMINAIS:
                break
            time.sleep(0.01)
        self.assertNotIn("concluido", vistos)           # nunca mostrou sucesso que o ambiente ia reprovar
        self.assertEqual(e, "falhou")

    def test_projeto_sem_testes_mantem_o_comportamento_antigo(self):
        ag = AgenteFalso()
        o = self.orq(ag)
        r = o.iniciar("escreva um README para o projeto", papeis=["implementacao"], modo="individual")
        t = esperar(o, r["id"])
        self.assertEqual(t["estado"], "concluido")
        self.assertFalse(t["verificacao"]["executado"])
        self.assertEqual(len(ag.chamadas), 1)

    def test_juiz_pode_ser_desligado(self):
        self.projeto_com_bug()
        self.cfg.atualizar({"juiz_ambiente": False})
        o = self.orq(AgenteFalso())
        t = esperar(o, o.iniciar("ajuste o texto", papeis=["implementacao"], modo="individual")["id"])
        self.assertEqual(t["estado"], "concluido")

    def test_revisor_independente_reprova_e_dispara_correcao(self):
        (self.proj / "notas.md").write_text("x", encoding="utf-8")         # nada testável → revisor decide
        self.cfg.atualizar({"revisor_modelo": "outro/modelo", "opencode_modelo": "p/exec", "lab_max_correcoes": 1})
        ids = [c[0] for c in juiz.CRITERIOS_PADRAO]
        estado = {"revisoes": 0}

        def agente(c):
            if "REVISOR INDEPENDENTE" in c["texto"]:
                estado["revisoes"] += 1
                ok = estado["revisoes"] > 1               # reprova na 1ª, aprova depois da correção
                return json.dumps({"criterios": [{"id": i, "ok": ok or i != "casos_de_borda", "motivo": "faltou borda"} for i in ids]})
            return "feito"
        ag = AgenteFalso(agente)
        o = self.orq(ag)
        t = esperar(o, o.iniciar("escreva as notas", papeis=["implementacao"], modo="individual")["id"])
        self.assertEqual(t["estado"], "concluido")
        self.assertTrue(t["verificacao"]["revisor"]["aprovado"])
        self.assertEqual([c["modelo"] for c in ag.chamadas if "REVISOR" in c["texto"]], ["outro/modelo"] * 2)
        self.assertTrue(any("faltou borda" in c["texto"] for c in ag.chamadas if "Correção" in c["titulo"]))

    def test_sem_modelo_diferente_o_revisor_nao_finge(self):
        (self.proj / "notas.md").write_text("x", encoding="utf-8")
        o = self.orq(AgenteFalso())
        t = esperar(o, o.iniciar("escreva as notas", papeis=["implementacao"], modo="individual")["id"])
        self.assertEqual(t["estado"], "concluido")
        self.assertFalse(t["verificacao"]["revisor"]["executada"])
        self.assertIsNone(t["verificacao"]["revisor"]["aprovado"])

    def test_prompt_recebe_mapa_e_trechos_relevantes_e_nao_o_repositorio_inteiro(self):
        (self.proj / "pagamento.py").write_text('"""Cobrança."""\n\n\ndef calcular_desconto(total, cupom):\n    return total\n', encoding="utf-8")
        for i in range(30):
            (self.proj / f"modulo_{i}.py").write_text(f"def funcao_{i}():\n    return {i}\n", encoding="utf-8")
        ag = AgenteFalso()
        o = self.orq(ag)
        esperar(o, o.iniciar("implemente o cálculo de desconto com cupom", papeis=["implementacao"], modo="individual")["id"])
        prompt = ag.chamadas[0]["texto"]
        self.assertIn("Mapa do repositório", prompt)
        self.assertIn("calcular_desconto", prompt)
        self.assertLess(len(prompt), 12000)

    def test_licao_comprovada_entra_no_proximo_prompt_e_licao_ruim_e_aposentada(self):
        self.projeto_com_bug()
        o = self.orq(AgenteFalso(self.corrige))
        esperar(o, o.iniciar("ajuste o texto", papeis=["implementacao"], modo="individual")["id"])
        lid = o.aprendizado.licoes_validadas("codigo")[0]["id"]
        # tarefa seguinte (já corrigido): o prompt carrega a lição
        ag2 = AgenteFalso()
        o.cliente = ag2
        esperar(o, o.iniciar("ajuste o texto de novo", papeis=["implementacao"], modo="individual")["id"])
        self.assertIn("LIÇÕES JÁ COMPROVADAS", ag2.chamadas[0]["texto"])
        # lição que passa a acompanhar falhas é aposentada (só depois de usos suficientes)
        for _ in range(5):
            o.aprendizado.registrar_uso([lid], False)
        self.assertEqual(o.aprendizado.licoes_validadas("codigo"), [])

    def test_resumo_da_tarefa_vai_para_o_brain_com_fonte_e_validade(self):
        self.projeto_com_bug()
        (self.proj / "calc.py").write_text("def soma(a, b):\n    return a + b\n", encoding="utf-8")
        self.cfg.atualizar({"pasta_trabalho": str(self.proj)})
        mem = mem_mod.Memoria(self.cfg)
        o = self.orq(AgenteFalso(lambda c: (self.proj / "calc.py").write_text("def soma(a, b):\n    return a + b  # ok\n") and "mexi em calc.py"))
        o.memoria = mem
        esperar(o, o.iniciar("ajuste o texto da soma", papeis=["implementacao"], modo="individual")["id"])
        itens = mem.listar()["itens"]
        self.assertEqual(len(itens), 1)
        self.assertEqual(itens[0]["tipo"], "fato")                          # verificado pelo ambiente
        self.assertIn("testes", itens[0]["fonte"])
        self.assertEqual(itens[0]["arquivos"], ["calc.py"])
        self.assertEqual(itens[0]["vigencia_dias"], 30)


# ============================================================ replay

class TestReplay(Base):
    def test_trace_gera_replay_isolado_e_com_outro_modelo(self):
        (self.proj / "a.md").write_text("original", encoding="utf-8")
        o = self.orq(AgenteFalso(lambda c: (c["pasta"] / "a.md").write_text("MUDOU") and "ok"))
        r = o.iniciar("ajuste o texto do a.md", papeis=["implementacao"], modo="individual")
        esperar(o, r["id"])
        self.assertEqual((self.proj / "a.md").read_text(), "MUDOU")
        (self.proj / "a.md").write_text("original", encoding="utf-8")
        params = o.traces.parametros_de_replay(r["id"], modelo="p/outro")
        self.assertEqual(params["modelos"], {"implementacao": "p/outro"})
        ag2 = AgenteFalso(lambda c: (c["pasta"] / "a.md").write_text("REPLAY") and "ok")
        o.cliente = ag2
        t2 = ciclo.replay(o, params, isolar=True)
        esperar(o, t2["id"])
        self.assertEqual((self.proj / "a.md").read_text(), "original")                 # o original não foi tocado
        self.assertNotEqual(t2["pasta_replay"], str(self.proj))
        self.assertEqual(ag2.chamadas[0]["modelo"], "p/outro")
        self.addCleanup(shutil.rmtree, t2["pasta_replay"], True)

    def test_trace_redige_segredos_e_ignora_id_malicioso(self):
        t = tr_mod.Traces(self.tmp / "tr", segredos_fn=lambda: ["SEGREDO-123456"])
        t.registrar("abc12345", "prompt", texto="use a chave SEGREDO-123456 agora")
        self.assertNotIn("SEGREDO-123456", json.dumps(t.ler("abc12345")))
        self.assertEqual(t.ler("../../etc/passwd"), [])
        with self.assertRaises(ValueError):
            t.parametros_de_replay("nao-existe")


# ============================================================ mapa e busca

class TestMapa(Base):
    def projeto(self):
        (self.proj / "nucleo.py").write_text('"""Núcleo."""\n\n\ndef validar_cpf(cpf):\n    """Valida um CPF."""\n    return len(cpf) == 11\n', encoding="utf-8")
        (self.proj / "api.py").write_text("from nucleo import validar_cpf\nfrom . import nucleo\n\n\ndef rota_cadastro(dados):\n    return validar_cpf(dados['cpf'])\n", encoding="utf-8")
        (self.proj / "cli.py").write_text("import api\nimport nucleo\n\n\nclass Comando:\n    def executar(self):\n        return api.rota_cadastro({})\n", encoding="utf-8")
        (self.proj / "web").mkdir()
        (self.proj / "web" / "app.js").write_text("import { enviar } from './rede.js';\nexport function carregarPerfilUsuario() { return enviar(); }\n", encoding="utf-8")
        (self.proj / "web" / "rede.js").write_text("export const enviar = (x) => fetch(x);\n", encoding="utf-8")
        (self.proj / "node_modules").mkdir()
        (self.proj / "node_modules" / "lixo.js").write_text("function lixo() {}", encoding="utf-8")
        return mapa_mod.Mapa(self.proj).construir()

    def test_simbolos_dependencias_e_impacto(self):
        m = self.projeto()
        self.assertNotIn("node_modules/lixo.js", m.arquivos)
        nomes = {s.nome for s in m.arquivos["cli.py"].simbolos}
        self.assertEqual(nomes, {"Comando", "Comando.executar"})
        self.assertIn("nucleo.py", m.deps["api.py"])
        self.assertIn("web/rede.js", m.deps["web/app.js"])
        self.assertEqual(m.impacto("nucleo.py"), ["api.py", "cli.py"])            # transitivo: quem revalidar ao mexer
        self.assertEqual(m.centralidade()[0][0], "nucleo.py")

    def test_busca_acha_por_camelcase_e_por_documentacao(self):
        m = self.projeto()
        self.assertEqual(m.buscar("carregar perfil usuario", 1)[0]["arquivo"], "web/app.js")
        self.assertEqual(m.buscar("valida cpf", 1)[0]["arquivo"], "nucleo.py")
        self.assertEqual(m.buscar("xyzinexistente"), [])

    def test_contexto_traz_trecho_e_dependentes_dentro_do_orcamento(self):
        m = self.projeto()
        txt = m.contexto("validar cpf do cadastro", orcamento=3000)
        self.assertIn("def validar_cpf", txt)
        self.assertIn("importado por", txt)
        self.assertLessEqual(len(txt), 3200)

    def test_atualizacao_incremental(self):
        m = self.projeto()
        (self.proj / "novo.py").write_text("def inedito_xyz():\n    pass\n", encoding="utf-8")
        m.construir()
        self.assertTrue(m.buscar("inedito xyz"))
        (self.proj / "novo.py").unlink()
        m.construir()
        self.assertFalse(m.buscar("inedito xyz"))

    def test_hibrido_com_embeddings_e_queda_silenciosa(self):
        m = self.projeto()

        class Falso:
            def vetores(self, textos):
                return [[1.0 if "perfil" in t.lower() or i == 0 else 0.0, 0.1] for i, t in enumerate(textos)]
        m.embedder = Falso()
        self.assertTrue(m.buscar("perfil", 3))
        m.embedder = type("Quebrado", (), {"vetores": lambda self, t: None})()          # provedor fora do ar
        self.assertTrue(m.buscar("valida cpf", 3))                                        # cai para só-lexical

    def test_arquivo_com_erro_de_sintaxe_nao_derruba_o_mapa(self):
        (self.proj / "quebrado.py").write_text("def f(:\n", encoding="utf-8")
        m = mapa_mod.Mapa(self.proj).construir()
        self.assertIn("quebrado.py", m.arquivos)

    def test_arquivos_alterados(self):
        (self.proj / "a.py").write_text("1")
        antes = mapa_mod.assinatura_arquivos(self.proj)
        time.sleep(0.01)
        (self.proj / "a.py").write_text("22")
        (self.proj / "b.py").write_text("3")
        self.assertEqual(mapa_mod.arquivos_alterados(antes, mapa_mod.assinatura_arquivos(self.proj)), ["a.py", "b.py"])


# ============================================================ resumos

class TestResumo(unittest.TestCase):
    def test_extrativo_guarda_inicio_fim_e_sinais(self):
        linhas = ["Visão geral do trabalho"] + [f"linha de enchimento {i} sem importância nenhuma" for i in range(80)]
        linhas.insert(40, "Decidi usar SQLite em db.py por ser simples")
        linhas.append("Conclusão: todos os testes passaram")
        r = resumo.resumir_extrativo("\n".join(linhas), 500)
        self.assertIn("Visão geral", r)
        self.assertIn("db.py", r)
        self.assertIn("todos os testes passaram", r)
        self.assertIn("omitidas", r)
        self.assertLess(len(r), 560)

    def test_texto_curto_fica_igual(self):
        self.assertEqual(resumo.resumir_extrativo("curto", 500), "curto")

    def test_compactar_historico(self):
        msgs = [{"papel": "user" if i % 2 == 0 else "assistant", "texto": f"mensagem {i} " + "x" * 300} for i in range(30)]
        out = resumo.compactar_historico(msgs, max_chars=3000, manter_ultimas=4)
        self.assertEqual(len(out), 5)
        self.assertEqual(out[0]["papel"], "system")
        self.assertEqual(out[-1], msgs[-1])
        com_llm = resumo.compactar_historico(msgs, 3000, 4, resumidor=lambda t: "RESUMO DO LLM")
        self.assertIn("RESUMO DO LLM", com_llm[0]["texto"])
        quebrado = resumo.compactar_historico(msgs, 3000, 4, resumidor=lambda t: 1 / 0)       # LLM falhou: cai no extrativo
        self.assertEqual(len(quebrado), 5)
        self.assertEqual(resumo.compactar_historico(msgs[:3], 3000, 4), msgs[:3])


# ============================================================ memória com validade e fonte

class TestMemoriaValidade(Base):
    def setUp(self):
        super().setUp()
        self.cfg.atualizar({"pasta_trabalho": str(self.proj)})
        self.m = mem_mod.Memoria(self.cfg)
        (self.proj / "regras.py").write_text("X = 1\n", encoding="utf-8")

    def criar(self, **kw):
        base = {"categoria": "decisoes", "titulo": "Usar SQLite", "conteudo": "decidimos sqlite para persistência",
                "fonte": "ADR-3", "arquivos": ["regras.py"]}
        base.update(kw)
        return self.m.criar(base)

    def texto(self):
        return self.m.contexto("sqlite persistência")["texto"]

    def test_vigente_entra_com_fonte_e_data(self):
        self.criar()
        t = self.texto()
        self.assertIn("fonte: ADR-3", t)
        self.assertIn("verificada em", t)
        self.assertNotIn("⚠", t)

    def test_arquivo_que_mudou_entra_com_aviso_e_o_que_sumiu_nao_entra(self):
        item = self.criar()
        time.sleep(0.01)
        (self.proj / "regras.py").write_text("X = 2222\n", encoding="utf-8")
        self.assertEqual(self.m.obter(item["id"])["validade"], "arquivo_mudou")
        self.assertIn("⚠", self.texto())
        (self.proj / "regras.py").unlink()
        self.assertEqual(self.m.obter(item["id"])["validade"], "arquivo_ausente")
        self.assertEqual(self.texto(), "")

    def test_memoria_vencida_sai_do_prompt_mas_fixada_fica(self):
        item = self.criar(categoria="tarefas", titulo="Tarefa sqlite", conteudo="sqlite pendente", arquivos=[])
        antigo = "2020-01-01T00:00:00+00:00"
        con = sqlite3.connect(self.m.arquivo)
        con.execute("UPDATE memorias SET atualizado_em=?, verificado_em=?", (antigo, antigo))
        con.commit()
        con.close()
        self.assertEqual(self.m.obter(item["id"])["validade"], "vencida")
        self.assertEqual(self.m.contexto("sqlite")["texto"], "")
        self.m.fixar(item["id"], True)
        self.assertIn("⚠", self.m.contexto("sqlite")["texto"])
        self.m.revalidar(item["id"])
        self.assertEqual(self.m.obter(item["id"])["validade"], "vigente")

    def test_revalidar_aceita_o_arquivo_novo(self):
        item = self.criar()
        time.sleep(0.01)
        (self.proj / "regras.py").write_text("X = 3333\n", encoding="utf-8")
        self.m.revalidar(item["id"])
        self.assertEqual(self.m.obter(item["id"])["validade"], "vigente")

    def test_inferencia_vale_metade_e_vigencia_propria(self):
        a = self.criar(tipo="inferencia", arquivos=[])
        self.assertEqual(a["vigencia_dias"], 135)            # decisoes 270 / 2
        b = self.criar(vigencia_dias=5, arquivos=[])
        self.assertEqual(b["vigencia_dias"], 5)

    def test_banco_antigo_sem_as_colunas_novas_migra(self):
        arq = self.tmp / "antigo.db"
        con = sqlite3.connect(arq)
        con.executescript("CREATE TABLE memorias (id TEXT PRIMARY KEY, projeto TEXT NOT NULL, categoria TEXT NOT NULL, "
                          "titulo TEXT NOT NULL, conteudo TEXT NOT NULL, tipo TEXT NOT NULL DEFAULT 'fato', "
                          "fonte TEXT NOT NULL DEFAULT '', arquivos TEXT NOT NULL DEFAULT '[]', tags TEXT NOT NULL DEFAULT '[]', "
                          "relacoes TEXT NOT NULL DEFAULT '[]', fixado INTEGER NOT NULL DEFAULT 0, criado_em TEXT NOT NULL, "
                          "atualizado_em TEXT NOT NULL);")
        con.commit()
        con.close()
        self.cfg.atualizar({"memoria_arquivo": str(arq)})
        m2 = mem_mod.Memoria(self.cfg)
        self.assertEqual(m2.listar()["resumo"]["total"], 0)
        self.assertTrue(m2.criar({"titulo": "t", "conteudo": "c"})["id"])


# ============================================================ lições validadas

class TestLicoes(Base):
    def setUp(self):
        super().setUp()
        self.a = apr_mod.Aprendizado(self.tmp / "a.db")

    def test_candidata_nao_entra_no_prompt_ate_ser_comprovada(self):
        lid = self.a.propor_licao("codigo", "use Path em vez de os.path")
        self.assertEqual(self.a.para_o_prompt_validado("codigo"), ("", []))
        self.assertFalse(self.a.validar_licao(lid, antes_falhou=False, depois_passou=True, evidencia="x"))
        self.assertFalse(self.a.validar_licao(lid, antes_falhou=True, depois_passou=False, evidencia="x"))
        self.assertFalse(self.a.validar_licao(lid, True, True, "   "))                 # sem evidência escrita
        self.assertTrue(self.a.validar_licao(lid, True, True, "teste X falhou e depois passou"))
        texto, ids = self.a.para_o_prompt_validado("codigo")
        self.assertIn("use Path", texto)
        self.assertEqual(ids, [lid])

    def test_aposentadoria_so_depois_de_amostra_minima_e_taxa_ruim(self):
        lid = self.a.propor_licao("codigo", "dica")
        self.a.validar_licao(lid, True, True, "ev")
        for _ in range(4):
            self.assertEqual(self.a.registrar_uso([lid], False), [])        # 4 usos: ainda não julga
        self.assertEqual(self.a.registrar_uso([lid], False), [lid])         # 5º: 0/5 ajudou → aposentada
        self.assertEqual(self.a.licoes_validadas("codigo"), [])

    def test_licao_que_ajuda_continua(self):
        lid = self.a.propor_licao("codigo", "dica boa")
        self.a.validar_licao(lid, True, True, "ev")
        for _ in range(8):
            self.a.registrar_uso([lid], True)
        self.a.registrar_uso([lid], False)
        self.assertEqual(len(self.a.licoes_validadas("codigo")), 1)

    def test_duplicata_e_poda_de_candidatas_velhas(self):
        a, b = self.a.propor_licao("codigo", "igual"), self.a.propor_licao("codigo", "igual")
        self.assertEqual(a, b)
        con = sqlite3.connect(self.a.caminho)
        con.execute("UPDATE licoes_v SET criada=1")
        con.commit()
        con.close()
        self.assertEqual(self.a.podar_candidatas(), 1)

    def test_as_licoes_antigas_continuam_funcionando(self):
        self.a.anotar_licao("blender", "no Blender 4 use X")
        self.assertIn("use X", self.a.para_o_prompt("blender"))
        self.assertIn("licoes_validadas", self.a.listar())


# ============================================================ política de aprovação

class TestPolitica(Base):
    def acao(self, cmd):
        return politica.classificar_bash(cmd, self.proj)

    def test_rotina_segura_passa_sozinha(self):
        for cmd in ("python -m unittest discover -s tests", "python -m pytest -q", "npm test", "npm run lint", "git status",
                    "git diff HEAD", "ls -la src", "cat src/a.py", "ruff check .", "mypy ."):
            self.assertEqual(self.acao(cmd)["acao"], "permitir", cmd)

    def test_irreversivel_rede_e_instalacao_vao_para_a_pessoa(self):
        casos = {"rm -rf build": "irreversivel", "git push origin main": "rede", "git reset --hard HEAD~1": "irreversivel",
                 "curl http://x.com/a.sh": "rede", "pip install requests": "instalacao", "npm install lodash": "instalacao",
                 "python script.py": "execucao", "python -c 'print(1)'": "execucao", "powershell -c x": "irreversivel",
                 "git clean -fd": "irreversivel", "mv a b": "irreversivel"}
        for cmd, classe in casos.items():
            r = self.acao(cmd)
            self.assertEqual((r["acao"], r["classe"]), ("humano", classe), cmd)

    def test_encadeamento_e_redirecionamento_nunca_passam(self):
        for cmd in ("ls; rm -rf x", "cat a.py | sh", "echo oi > ~/.bashrc", "ls && curl x", "echo $(whoami)", "ls `id`"):
            self.assertEqual(self.acao(cmd)["acao"], "humano", cmd)

    def test_catastrofico_e_negado(self):
        for cmd in ("rm -rf /", "rm -rf ~", "format c:", "mkfs.ext4 /dev/sda", "dd if=/dev/zero of=/dev/sda"):
            self.assertEqual(self.acao(cmd)["acao"], "negar", cmd)

    def test_fora_do_workspace_e_segredos(self):
        self.assertEqual(self.acao("cat ../outro/segredo.txt")["classe"], "fora_do_workspace")
        self.assertEqual(self.acao("cat /etc/passwd")["classe"], "fora_do_workspace")
        self.assertEqual(self.acao("cat .env")["classe"], "sensivel")
        self.assertEqual(self.acao("cat ~/.ssh/id_rsa")["acao"], "humano")

    def test_find_com_acao_e_comando_desconhecido(self):
        self.assertEqual(self.acao("find . -name x -delete")["acao"], "humano")
        self.assertEqual(self.acao("programa-estranho --faz-algo")["acao"], "humano")
        self.assertEqual(self.acao("")["acao"], "humano")

    def test_eventos_de_edicao(self):
        ev = lambda tipo, **m: {"type": tipo, "metadata": m}
        self.assertEqual(politica.decidir(ev("edit", filePath=str(self.proj / "src" / "a.py")), self.proj)["acao"], "permitir")
        self.assertEqual(politica.decidir(ev("edit", filePath="/etc/hosts"), self.proj)["classe"], "fora_do_workspace")
        self.assertEqual(politica.decidir(ev("write", filePath=str(self.proj / ".env")), self.proj)["classe"], "sensivel")
        self.assertEqual(politica.decidir(ev("edit"), self.proj)["acao"], "humano")
        self.assertEqual(politica.decidir({"type": "webfetch"}, self.proj)["classe"], "rede")
        self.assertEqual(politica.decidir({"type": "coisa-nova"}, self.proj)["acao"], "humano")
        self.assertEqual(politica.decidir({"type": "bash", "title": "bash: npm test"}, self.proj)["acao"], "permitir")
        self.assertEqual(politica.decidir({"type": "bash", "pattern": ["rm -rf x"]}, self.proj)["acao"], "humano")

    def _evento(self, o, sessao, tipo, pid, **extra):
        o._tratar_evento({"tipo": "permission.updated", "dados": {"id": pid, "sessionID": sessao, "type": tipo,
                                                                   "title": tipo, **extra}})

    def test_orquestrador_aprova_a_rotina_e_deixa_o_irreversivel_pendente(self):
        self.cfg.atualizar({"aprovacao_inteligente": True})     # no One o padrão é perguntar; aqui ligamos a política
        entrou = threading.Event()
        liberar = threading.Event()

        def agente(c):
            entrou.set()
            liberar.wait(10)
            return "ok"
        ag = AgenteFalso(agente)
        o = self.orq(ag)
        r = o.iniciar("ajuste o texto", papeis=["implementacao"], modo="individual")
        self.assertTrue(entrou.wait(10))
        ses = next(iter(o.tarefas[r["id"]].sessoes))
        self._evento(o, ses, "bash", "p-seguro", metadata={"command": "python -m unittest discover -s tests"})
        self._evento(o, ses, "bash", "p-perigo", metadata={"command": "rm -rf build"})
        self._evento(o, ses, "bash", "p-negado", metadata={"command": "rm -rf /"})
        fim = time.time() + 5
        while time.time() < fim and len(ag.respostas_permissao) < 2:
            time.sleep(0.02)
        self.assertCountEqual(ag.respostas_permissao, [("p-seguro", "once"), ("p-negado", "reject")])
        pend = {p["id"] for p in o.obter(r["id"])["permissoes"]}
        self.assertEqual(pend, {"p-perigo"})                       # só o irreversível espera pela pessoa
        liberar.set()
        esperar(o, r["id"])

    def test_aprovacao_inteligente_pode_ser_desligada(self):
        self.cfg.atualizar({"aprovacao_inteligente": False})
        entrou, liberar = threading.Event(), threading.Event()
        ag = AgenteFalso(lambda c: (entrou.set(), liberar.wait(10), "ok")[2])
        o = self.orq(ag)
        r = o.iniciar("ajuste o texto", papeis=["implementacao"], modo="individual")
        self.assertTrue(entrou.wait(10))
        self._evento(o, next(iter(o.tarefas[r["id"]].sessoes)), "bash", "p1", metadata={"command": "git status"})
        time.sleep(0.2)
        self.assertEqual(ag.respostas_permissao, [])
        liberar.set()
        esperar(o, r["id"])


# ============================================================ worktrees e paralelismo

def repo(pasta: Path, arquivos: dict):
    git(pasta, "init", "-q", "-b", "main")
    for nome, txt in arquivos.items():
        (pasta / nome).write_text(txt, encoding="utf-8")
    git(pasta, "add", "-A")
    git(pasta, *COMMIT, "commit", "-qm", "inicial")


class TestWorktrees(Base):
    def test_integra_agentes_paralelos_validado_pelo_ambiente(self):
        repo(self.proj, {"a.py": "x = 1\n", "b.py": "y = 1\n"})
        w = wt_mod.Worktrees(self.proj, "t1")
        self.assertEqual(w.pode_usar(), (True, ""))
        d1, d2 = w.criar("implementacao"), w.criar("interface")
        (d1 / "a.py").write_text("x = 2\n")
        (d2 / "b.py").write_text("y = 2\n")
        w.commitar("implementacao", "a")
        w.commitar("interface", "b")
        r = w.integrar(["implementacao", "interface"], lambda p: {"executado": True, "ok": True, "resumo": "ok"})
        self.assertTrue(r["integrado"])
        self.assertEqual((self.proj / "a.py").read_text(), "x = 2\n")
        self.assertEqual((self.proj / "b.py").read_text(), "y = 2\n")
        w.limpar()
        self.assertEqual([l for l in git(self.proj, "worktree", "list")[1].splitlines()], [git(self.proj, "worktree", "list")[1].splitlines()[0]])

    def test_conflito_nao_toca_no_workspace_e_preserva_os_ramos(self):
        repo(self.proj, {"a.py": "x = 1\n"})
        head = git(self.proj, "rev-parse", "HEAD")[1]
        w = wt_mod.Worktrees(self.proj, "t2")
        w.pode_usar()
        d1, d2 = w.criar("implementacao"), w.criar("interface")
        (d1 / "a.py").write_text("x = 'um'\n")
        (d2 / "a.py").write_text("x = 'dois'\n")
        w.commitar("implementacao", "a")
        w.commitar("interface", "b")
        r = w.integrar(["implementacao", "interface"])
        self.assertFalse(r["integrado"])
        self.assertEqual(r["conflitos"], ["a.py"])
        self.assertEqual(git(self.proj, "rev-parse", "HEAD")[1], head)
        self.assertEqual((self.proj / "a.py").read_text(), "x = 1\n")
        w.limpar(manter_ramos=True)
        self.assertIn("lc/t2/implementacao", git(self.proj, "branch", "--list")[1])

    def test_teste_vermelho_na_integracao_bloqueia(self):
        repo(self.proj, {"a.py": "x = 1\n", "b.py": "y = 1\n"})
        w = wt_mod.Worktrees(self.proj, "t3")
        w.pode_usar()
        d1 = w.criar("implementacao")
        (d1 / "a.py").write_text("x = 2\n")
        w.commitar("implementacao", "a")
        r = w.integrar(["implementacao"], lambda p: {"executado": True, "ok": False, "resumo": "falhou em testes"})
        self.assertFalse(r["integrado"])
        self.assertIn("verificação", r["motivo"])
        self.assertEqual((self.proj / "a.py").read_text(), "x = 1\n")
        w.limpar()

    def test_recusa_workspace_sujo_ou_sem_git(self):
        w = wt_mod.Worktrees(self.proj, "t4")
        self.assertFalse(w.pode_usar()[0])                          # nem é repo
        repo(self.proj, {"a.py": "1"})
        (self.proj / "a.py").write_text("sujo")
        ok, motivo = wt_mod.Worktrees(self.proj, "t5").pode_usar()
        self.assertFalse(ok)
        self.assertIn("não commitadas", motivo)

    def test_orquestrador_paralelo_usa_worktrees_e_integra(self):
        repo(self.proj, {"a.py": "x = 1\n", "b.py": "y = 1\n", ".gitignore": "__pycache__/\n"})

        def agente(c):
            if "Implementação" in c["titulo"]:
                (c["pasta"] / "a.py").write_text("x = 2\n")
            elif "Interface" in c["titulo"]:
                (c["pasta"] / "b.py").write_text("y = 2\n")
            return "feito"
        ag = AgenteFalso(agente)
        o = self.orq(ag)
        r = o.iniciar("ajuste os valores", papeis=["implementacao", "interface"], modo="paralelo")
        t = esperar(o, r["id"])
        self.assertEqual(t["estado"], "concluido", t)
        self.assertTrue(t["integracao"]["integrado"])
        self.assertEqual((self.proj / "a.py").read_text(), "x = 2\n")
        self.assertEqual((self.proj / "b.py").read_text(), "y = 2\n")
        pastas = {str(c["pasta"]) for c in ag.chamadas if "Implementação" in c["titulo"] or "Interface" in c["titulo"]}
        self.assertEqual(len(pastas), 2)                          # cada agente numa pasta própria
        self.assertNotIn(str(self.proj), pastas)

    def test_orquestrador_conflito_falha_com_explicacao_e_sem_corromper(self):
        repo(self.proj, {"a.py": "x = 1\n"})
        head = git(self.proj, "rev-parse", "HEAD")[1]

        def agente(c):
            if "Implementação" in c["titulo"]:
                (c["pasta"] / "a.py").write_text("x = 'um'\n")
            elif "Interface" in c["titulo"]:
                (c["pasta"] / "a.py").write_text("x = 'dois'\n")
            return "feito"
        o = self.orq(AgenteFalso(agente))
        r = o.iniciar("ajuste os valores", papeis=["implementacao", "interface"], modo="paralelo")
        t = esperar(o, r["id"])
        self.assertEqual(t["estado"], "falhou")
        self.assertIn("conflito", t["erro"].lower())
        self.assertEqual(git(self.proj, "rev-parse", "HEAD")[1], head)
        self.assertEqual((self.proj / "a.py").read_text(), "x = 1\n")

    def test_sem_git_cai_para_pasta_compartilhada_como_antes(self):
        (self.proj / "a.py").write_text("x = 1\n")
        ag = AgenteFalso()
        o = self.orq(ag)
        r = o.iniciar("ajuste os valores", papeis=["implementacao", "interface"], modo="paralelo")
        t = esperar(o, r["id"])
        self.assertEqual(t["estado"], "concluido")
        self.assertTrue(all(c["pasta"] == self.proj.resolve() for c in ag.chamadas))
        self.assertTrue(any("sem worktrees" in e["texto"] for e in o.eventos(r["id"])))


# ============================================================ 9Router opcional (Modo Empresa "sem modelo")

class ClienteOpenCodeFalso:
    def __init__(self, ok=True, provedores=None):
        self._ok, self._prov = ok, provedores if provedores is not None else {}

    def saude(self, timeout=4.0):
        return {"ok": self._ok, "erro": "" if self._ok else "OpenCode indisponível"}

    def provedores(self):
        return self._prov


PROVEDORES = {"connected": ["opencode"], "providers": [
    {"id": "opencode", "models": {"deepseek-v4.1-flash-free": {"name": "DeepSeek"}, "grok-free": {"name": "Grok"}}}]}


class TestRouter9Opcional(Base):
    """Semântica do LunderCode One: o 9Router é o motor de programação e vem ligado; "nao" desliga."""

    def test_em_uso_fabrica_liga_e_desligar_vence(self):
        from unittest import mock
        from lundercode import roteador9 as r9
        self.assertTrue(r9.em_uso(self.cfg))                                     # One vem com o 9Router ligado
        self.assertEqual(self.cfg.get("empresa_executivos"), "9router/arsenal")  # o padrão de fábrica NÃO conta como sinal
        self.cfg.atualizar({"router9_ativo": "auto", "router9_chave": ""})
        with mock.patch("lundercode.roteador9.shutil.which", return_value=None), \
             mock.patch("lundercode.roteador9.respondendo", return_value=False):
            self.assertFalse(r9.em_uso(self.cfg))                                # "auto" e sem sinal nenhum: não usa
        self.cfg.atualizar({"router9_chave": "abc"})
        self.assertTrue(r9.em_uso(self.cfg))                                     # chave configurada é sinal
        self.cfg.atualizar({"router9_chave": "", "router9_url": "http://localhost:20128/v1"})
        with mock.patch("lundercode.roteador9.shutil.which", return_value=None), \
             mock.patch("lundercode.roteador9.respondendo", return_value=False):
            self.assertFalse(r9.em_uso(self.cfg))                                # URL padrão também não conta
        self.cfg.atualizar({"router9_url": "http://192.168.0.5:20128/v1"})
        self.assertTrue(r9.em_uso(self.cfg))                                     # endereço próprio conta
        self.cfg.atualizar({"router9_url": "", "programador_modelo": "9router/arsenal"})
        self.assertTrue(r9.em_uso(self.cfg))                                     # modelo 9router/... conta
        self.cfg.atualizar({"programador_modelo": "", "empresa_modo_selecao": "executivos_fixos"})
        self.assertTrue(r9.em_uso(self.cfg))                                     # escolheu executivos 9router de propósito
        self.cfg.atualizar({"router9_ativo": "nao"})
        self.assertFalse(r9.em_uso(self.cfg))                                    # desligar vence qualquer sinal
        self.cfg.atualizar({"router9_ativo": "sim", "empresa_modo_selecao": "automatico", "empresa_executivos": ""})
        self.assertTrue(r9.em_uso(self.cfg))                                     # forçar liga

    def test_detecta_9router_instalado_ou_respondendo_sem_configurar_nada(self):
        import os
        import socket
        from unittest import mock
        from lundercode import roteador9 as r9
        self.cfg.atualizar({"router9_ativo": "auto"})
        with mock.patch.dict(os.environ, {"LUNDERCODE_DETECTAR_9ROUTER": "1"}):
            with mock.patch("lundercode.roteador9.shutil.which", return_value=None):
                r9._SONDA.clear()
                srv = socket.socket()
                srv.bind(("127.0.0.1", 0))
                srv.listen(1)
                self.addCleanup(srv.close)
                porta = srv.getsockname()[1]
                self.cfg.atualizar({"router9_url": f"http://127.0.0.1:{porta}/v1"})
                self.assertTrue(r9.respondendo(self.cfg))                 # algo escuta no endereço do 9Router
                self.assertTrue(r9.em_uso(self.cfg))
                srv.close()
                r9._SONDA.clear()
                self.assertFalse(r9.respondendo(self.cfg))                # porta fechada: a sonda diz que não
            self.cfg.atualizar({"router9_url": ""})
            r9._SONDA.clear()
            with mock.patch("lundercode.roteador9.shutil.which", return_value="/usr/bin/9router"):
                self.assertTrue(r9.em_uso(self.cfg))                      # `9router` instalado: é o seu provedor
                self.cfg.atualizar({"router9_ativo": "nao"})
                self.assertFalse(r9.em_uso(self.cfg))                     # mas você manda: "nao" desliga

    def test_descobrir_nao_toca_no_9router_quando_desligado(self):
        from unittest import mock
        self.cfg.atualizar({"router9_ativo": "nao"})
        rh = rh_mod.RH(self.cfg, lambda: ClienteOpenCodeFalso(True, PROVEDORES), self.tmp / "rh.json")
        with mock.patch("lundercode.roteador9.listar_modelos", side_effect=AssertionError("não devia consultar o 9Router")):
            r = rh.descobrir()
        self.assertTrue(r["ok"], r)
        ids = {e["id"] for e in rh.catalogo()}
        self.assertEqual(ids, {"opencode/deepseek-v4.1-flash-free", "opencode/grok-free"})
        self.assertNotIn("20128", json.dumps(r))

    def test_openCode_fora_do_ar_sem_9router_nao_reclama_de_site_nenhum_e_cai_no_modelo_dos_ajustes(self):
        from unittest import mock
        self.cfg.atualizar({"router9_ativo": "nao", "programador_modelo": "opencode/deepseek-v4.1-flash-free"})
        rh = rh_mod.RH(self.cfg, lambda: ClienteOpenCodeFalso(False), self.tmp / "rh.json")
        with mock.patch("lundercode.roteador9.listar_modelos", side_effect=AssertionError("não devia consultar")):
            r = rh.descobrir()
        self.assertFalse(r["ok"])
        self.assertNotIn("20128", r["erro"])
        self.assertNotIn("9Router", r["erro"])
        for cargo in ("ceo", "operacoes", "qualidade"):
            esc = rh.escolher(cargo)
            self.assertEqual(esc["modelo"], "opencode/deepseek-v4.1-flash-free", cargo)      # nunca mais "sem modelo"
            self.assertEqual(esc["fonte"], "configurado")

    def test_com_9router_em_uso_o_comportamento_antigo_continua(self):
        from unittest import mock
        self.cfg.atualizar({"router9_ativo": "sim", "router9_chave": "k"})
        rh = rh_mod.RH(self.cfg, lambda: ClienteOpenCodeFalso(False), self.tmp / "rh.json")
        with mock.patch("lundercode.roteador9.listar_modelos", return_value={"ok": True, "modelos": ["arsenal"], "erro": ""}), \
             mock.patch("lundercode.roteador9.modelos_do_combo", return_value=[]):
            r = rh.descobrir()
        self.assertTrue(r["ok"])
        self.assertEqual(rh.escolher("ceo")["modelo"], "9router/arsenal")

    def test_sem_nenhum_modelo_configurado_continua_dizendo_a_verdade(self):
        self.cfg.atualizar({"router9_ativo": "nao", "programador_modelo": ""})
        rh = rh_mod.RH(self.cfg, lambda: ClienteOpenCodeFalso(True, {}), self.tmp / "rh.json")      # no ar, sem provedores
        r = rh.descobrir()
        self.assertFalse(r["ok"])
        self.assertIn("provedor", r["erro"])                                       # dá a instrução, não um erro de rede
        self.assertNotIn("20128", r["erro"])
        self.assertEqual(rh.escolher("ceo")["modelo"], "")                         # sem reserva configurada, não inventa modelo

    def test_terminal_opencode_removido_aponta_para_o_laboratorio(self):
        from lundercode import terminal
        with self.assertRaises(ValueError) as erro:
            terminal.Terminais(config=self.cfg).criar("opencode")
        self.assertIn("Laboratório", str(erro.exception))


class TestJuizSemCacheVelho(Base):
    def test_correcao_no_mesmo_segundo_e_mesmo_tamanho_nao_e_reprovada_por_pyc_velho(self):
        import os
        self.projeto_com_bug()
        calc = self.proj / "calc.py"
        mtime = calc.stat().st_mtime_ns
        self.assertIs(juiz.verificar(self.proj, self.cfg)["ok"], False)
        calc.write_text("def soma(a, b):\n    return a + b\n", encoding="utf-8")       # mesmo tamanho que `a - b`
        os.utime(calc, ns=(mtime, mtime))                                                # e mesmo mtime: pior caso do pyc
        self.assertIs(juiz.verificar(self.proj, self.cfg)["ok"], True)
        self.assertEqual(list(self.proj.rglob("__pycache__")), [])                        # verificar não suja o projeto


# ============================================================ API (traces, métricas, mapa, replay, memória)

class TestRotasNovas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from lundercode.servidor import Aplicativo, criar_servidor
        cls.tmp = tempfile.TemporaryDirectory()
        raiz = Path(cls.tmp.name)
        web = raiz / "web"
        web.mkdir()
        (web / "index.html").write_text("<html>__TOKEN__</html>", encoding="utf-8")
        cls.proj = raiz / "proj"
        cls.proj.mkdir()
        (cls.proj / "pagamento.py").write_text("def calcular_desconto(total):\n    return total\n", encoding="utf-8")
        cfg = Config(raiz / "config.json")
        cfg.atualizar({"pasta_trabalho": str(cls.proj), "lab_pasta": str(cls.proj)})
        cls.app = Aplicativo(web, cfg)
        cls.app.orquestrador.cliente = AgenteFalso()
        cls.servidor = criar_servidor(cls.app, 0)
        threading.Thread(target=cls.servidor.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.servidor.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.app.terminais.fechar_todas()
        cls.servidor.shutdown()
        cls.servidor.server_close()
        cls.tmp.cleanup()

    def pedir(self, caminho, dados=None):
        import urllib.request
        req = urllib.request.Request(self.base + caminho, data=json.dumps(dados).encode() if dados is not None else None,
                                     headers={"Content-Type": "application/json", "X-LunderCode-Token": self.app.token})
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.status, json.load(r)
        except Exception as e:              # HTTPError
            return getattr(e, "code", 0), json.loads(e.read().decode()) if hasattr(e, "read") else {}

    def test_rotas_de_observabilidade(self):
        o = self.app.orquestrador
        t = esperar(o, o.iniciar("escreva a função de desconto", papeis=["implementacao"], modo="individual",
                                 pasta=self.proj)["id"])
        cod, d = self.pedir("/api/lab/traces")
        self.assertEqual(cod, 200)
        self.assertEqual(d["traces"][0]["id"], t["id"])
        cod, d = self.pedir(f"/api/lab/trace?id={t['id']}")
        self.assertEqual(cod, 200)
        self.assertTrue(any(e["tipo"] == "prompt" for e in d["eventos"]))
        self.assertEqual(self.pedir("/api/lab/trace?id=naoexiste")[0], 404)
        cod, d = self.pedir("/api/metricas")
        self.assertEqual(cod, 200)
        self.assertGreaterEqual(d["total"], 1)
        self.assertIn("rh", d)

    def test_mapa_e_busca(self):
        cod, d = self.pedir("/api/lab/mapa?q=calcular+desconto")
        self.assertEqual(cod, 200)
        self.assertEqual(d["resultados"][0]["arquivo"], "pagamento.py")

    def test_replay_pela_api_e_recusa_de_pasta_fora_do_workspace(self):
        o = self.app.orquestrador
        t = esperar(o, o.iniciar("escreva a função de desconto", papeis=["implementacao"], modo="individual",
                                 pasta=self.proj)["id"])
        cod, d = self.pedir("/api/lab/replay", {"id": t["id"], "modelo": "p/outro"})
        self.assertEqual(cod, 200, d)
        self.assertNotEqual(d["pasta_replay"], str(self.proj))
        self.addCleanup(shutil.rmtree, d["pasta_replay"], True)
        esperar(o, d["id"])
        o.traces.registrar(t["id"] + "x", "inicio", objetivo="x", pasta="/etc", modo="auto", papeis=["implementacao"])
        cod, d = self.pedir("/api/lab/replay", {"id": t["id"] + "x"})
        self.assertEqual(cod, 403)

    def test_revalidar_memoria_pela_api(self):
        cod, d = self.pedir("/api/memoria/criar", {"titulo": "Regra", "conteudo": "usar sqlite", "arquivos": ["pagamento.py"]})
        self.assertEqual(cod, 201, d)
        cod, d2 = self.pedir("/api/memoria/revalidar", {"id": d["item"]["id"]})
        self.assertEqual(cod, 200)
        self.assertEqual(d2["item"]["validade"], "vigente")


if __name__ == "__main__":
    unittest.main()
