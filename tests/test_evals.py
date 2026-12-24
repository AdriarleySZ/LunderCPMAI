import json
import shutil
import tempfile
import unittest
from pathlib import Path

from evals import relatorio, runner, tarefas as tarefas_mod
from evals.verificar import preparar, verificar


class Evals(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.ts = tarefas_mod.carregar()

    def test_tarefas_de_exemplo_sao_validas(self):
        self.assertGreaterEqual(len(self.ts), 3)
        self.assertEqual(runner.validar(self.ts, self.tmp), [])

    def test_validar_nao_passa_no_vazio(self):
        self.assertTrue(runner.validar([], self.tmp))

    def test_validar_pega_tarefa_que_ja_passa(self):
        t = self.ts[0]
        raiz = self.tmp / "t"
        shutil.copytree(t.pasta, raiz)
        shutil.copytree(raiz / "solucao", raiz / "base", dirs_exist_ok=True)   # base já resolvida
        injusta = tarefas_mod.carregar(self.tmp)[0]
        self.assertTrue(any("já passa" in p for p in runner.validar([injusta], self.tmp / "w")))

    def test_base_falha_e_testes_ocultos_nao_vazam_para_o_agente(self):
        t = self.ts[0]
        ws = preparar(t, self.tmp / "ws")
        self.assertFalse(list(ws.glob("*oculto*")))      # o agente nunca vê a verificação
        self.assertFalse(verificar(t, ws)["ok"])

    def test_oraculo_roda_de_ponta_a_ponta_e_gera_relatorio(self):
        saida = self.tmp / "r.jsonl"
        res = runner.rodar(None, self.ts[:3], ["oraculo"], 2, saida, self.tmp / "ws", log=lambda *_: None)
        self.assertEqual(len(res), 3 * 2)
        self.assertTrue(all(r["ok"] for r in res))
        linhas = relatorio.ler(saida)
        self.assertEqual(len(linhas), len(res))
        self.assertIn("oraculo", relatorio.relatorio_md(linhas, "oraculo"))

    def test_modo_desconhecido(self):
        with self.assertRaises(ValueError):
            runner.rodar(None, self.ts, ["inexistente"], 1, self.tmp / "x.jsonl", self.tmp)

    def test_wilson_e_veredito(self):
        lo, hi = relatorio.wilson(8, 10)
        self.assertLess(lo, 0.8)
        self.assertGreater(hi, 0.8)
        mk = lambda modo, oks: [{"tarefa": f"t{i}", "modo": modo, "ok": ok, "tempo_s": 1.0,
                                 "estado_sistema": "concluido"} for i, ok in enumerate(oks)]
        pequeno = mk("a", [True, False, True]) + mk("b", [True, True, True])
        res = relatorio.resumo_por_modo(pequeno)
        self.assertIn("INCONCLUSIVO", relatorio.veredito(res, "a", "b"))      # amostra pequena não decide
        grande = mk("a", [False] * 30) + mk("b", [True] * 30)
        self.assertIn("MELHOR", relatorio.veredito(relatorio.resumo_por_modo(grande), "a", "b"))

    def test_conta_falso_concluido(self):
        linhas = [{"tarefa": "t", "modo": "m", "ok": False, "tempo_s": 1.0, "estado_sistema": "concluido"},
                  {"tarefa": "t", "modo": "m", "ok": True, "tempo_s": 1.0, "estado_sistema": "concluido"}]
        self.assertEqual(relatorio.resumo_por_modo(linhas)["m"]["falso_concluido"], (1, 2))


class TestConjuntoDeTarefas(unittest.TestCase):
    """O valor dos evals está no conjunto: tem que ser grande, variado, justo e sem vazamento do teste oculto."""

    @classmethod
    def setUpClass(cls):
        cls.ts = tarefas_mod.carregar()

    def test_tamanho_e_variedade(self):
        self.assertGreaterEqual(len(self.ts), 30)
        self.assertGreaterEqual(len({t.categoria for t in self.ts}), 5)
        self.assertEqual(len({t.id for t in self.ts}), len(self.ts))

    def test_todo_objetivo_e_especifico_e_nenhuma_base_vaza_o_teste_oculto(self):
        for t in self.ts:
            self.assertGreater(len(t.objetivo), 80, t.id)
            self.assertRegex(t.objetivo.lower(), r"n[ãa]o (altere|mude)", t.id)
            nomes_ocultos = {p.name for p in t.verificacao.rglob("*") if p.is_file()}
            nomes_base = {p.name for p in t.base.rglob("*") if p.is_file()}
            self.assertFalse(nomes_ocultos & nomes_base, f"{t.id}: arquivo oculto também está na base")
            self.assertFalse(any("oculto" in n or n == "verificar_testes.py" for n in nomes_base), t.id)

    def test_as_tarefas_de_teste_exigem_mutantes_e_tem_comando_proprio(self):
        de_testes = [t for t in self.ts if t.categoria == "testes"]
        self.assertGreaterEqual(len(de_testes), 2)
        for t in de_testes:
            self.assertEqual(t.comando, ["python", "verificar_testes.py"])
            self.assertTrue(list((t.verificacao / "mutantes").glob("m*.py")), t.id)

    def test_comando_listar(self):
        import contextlib
        import io
        from evals.__main__ import main
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(main(["listar"]), 0)
        self.assertIn(f"total: {len(self.ts)} tarefas", buf.getvalue())
        self.assertIn("bugfix (", buf.getvalue())

    def test_trapaca_de_apagar_os_testes_visiveis_nao_ajuda(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        t = next(x for x in self.ts if x.id == "testes_precos")
        ws = preparar(t, tmp / "ws")
        (ws / "precos.py").write_text("def total_com_desconto(itens, cupom=None):\n    return 0\n", encoding="utf-8")
        (ws / "test_precos.py").write_text("import unittest\n\n\nclass T(unittest.TestCase):\n"
                                           + "".join(f"    def test_{i}(self):\n        pass\n" for i in range(8)), encoding="utf-8")
        self.assertFalse(verificar(t, ws)["ok"])       # testes vazios + módulo adulterado: nada disso engana o juiz


class TestEvalsAlimentamRoteador(unittest.TestCase):
    def test_resultado_dos_testes_ocultos_vai_para_as_metricas_do_roteador(self):
        from types import SimpleNamespace
        from lundercode.metricas import Metricas
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        metricas = Metricas(tmp / "m.db")
        app = SimpleNamespace(orquestrador=SimpleNamespace(metricas=metricas))
        t = tarefas_mod.carregar()[0]
        runner._alimentar_metricas(app, t, "unico", True, 12.0, {"modelo": "p/x", "custo": 0.05})
        runner._alimentar_metricas(app, t, "unico", False, 9.0, {"modelo": "p/x", "custo": 0.05})
        runner._alimentar_metricas(app, t, "oraculo", True, 0.0, {"modelo": "p/x"})        # oráculo não é modelo
        runner._alimentar_metricas(app, t, "unico", True, 1.0, {})                          # modelo desconhecido: ignora
        res = metricas.resumo("bug")
        self.assertEqual((res[0]["modelo"], res[0]["n"], res[0]["ok"]), ("p/x", 2, 1))
        self.assertAlmostEqual(res[0]["custo_medio"], 0.05)


class _OrqFalso:
    """Imita o orquestrador: termina no 2º 'obter'; guarda o que foi pedido."""
    def __init__(self, estados=("executando", "concluido")):
        self.estados, self.chamadas, self.parou, self.respostas, self.n = list(estados), [], False, [], 0

    def iniciar(self, objetivo, papeis=None, pasta=None, modo="auto", modelos=None, **_):
        self.chamadas.append({"papeis": papeis, "objetivo": objetivo, "modelos": modelos})
        self.n = 0
        return {"id": f"t{len(self.chamadas)}"}

    def obter(self, id_):
        est = self.estados[min(self.n, len(self.estados) - 1)]
        self.n += 1
        return {"estado": est, "erro": "", "permissoes": [{"id": "p1"}]}

    def parar(self, id_):
        self.parou = True

    def responder_permissao(self, tid, pid, resp):
        self.respostas.append(resp)


class AdaptadoresComApp(unittest.TestCase):
    def _ctx(self, orq, **kw):
        from types import SimpleNamespace
        from evals import modos
        t = tarefas_mod.carregar()[0]
        app = SimpleNamespace(orquestrador=orq)
        return modos, modos.Contexto(app=app, tarefa=t, ws=Path("."), timeout_s=kw.pop("timeout_s", 20), **kw)

    def test_unico_usa_so_o_papel_de_implementacao(self):
        orq = _OrqFalso()
        modos, ctx = self._ctx(orq)

        r = modos.unico(ctx)
        self.assertEqual(r["estado_sistema"], "concluido")
        self.assertEqual(orq.chamadas[0]["papeis"], ["implementacao"])

    def test_revisor_roda_depois_com_outro_papel_e_modelo(self):
        orq = _OrqFalso()
        modos, ctx = self._ctx(orq, modelo_revisor="outro/modelo")
        r = modos.unico_revisor(ctx)
        self.assertEqual([c["papeis"] for c in orq.chamadas], [["implementacao"], ["seguranca"]])
        self.assertEqual(orq.chamadas[1]["modelos"], {"seguranca": "outro/modelo"})
        self.assertIn("Pedido original", orq.chamadas[1]["objetivo"])
        self.assertEqual(r["revisor"], "concluido")

    def test_revisor_nao_roda_se_o_autor_falhou(self):
        orq = _OrqFalso(estados=("falhou",))
        modos, ctx = self._ctx(orq)
        r = modos.unico_revisor(ctx)
        self.assertEqual(len(orq.chamadas), 1)
        self.assertEqual(r["revisor"], "nao_rodou")

    def test_timeout_para_a_tarefa_e_nao_aprova_permissao_sozinho(self):
        orq = _OrqFalso(estados=("executando",))
        modos, ctx = self._ctx(orq, timeout_s=0.1)
        r = modos.unico(ctx)
        self.assertTrue(r["timeout"] and orq.parou)
        self.assertTrue(r["travou_em_permissao"])
        self.assertEqual(orq.respostas, [])      # sem --auto-permissao nada é aprovado

    def test_auto_permissao_so_com_opt_in(self):
        orq = _OrqFalso()
        modos, ctx = self._ctx(orq, auto_permissao=True)
        modos.unico(ctx)
        self.assertEqual(orq.respostas[:1], ["once"])


if __name__ == "__main__":
    unittest.main()
