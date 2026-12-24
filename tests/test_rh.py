"""Testes do RH de modelos: descoberta, seleção, fixação e aprendizado — sem OpenCode real."""

import json
import sys
import tempfile
import time
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import os as _os_9r
_os_9r.environ.setdefault("LUNDERCODE_DETECTAR_9ROUTER", "0")  # testes não dependem do que a máquina tem
from lundercode.opencode import ErroOpenCode
from lundercode import rh as rh_mod
from lundercode.rh import RH, _extrair_json, classificar_falha, taxa_suavizada


PROVEDORES = {
    "providers": [
        {"id": "opencode", "name": "OpenCode", "models": {
            "deepseek-v4.1-flash-free": {"name": "DeepSeek V4.1 Flash", "tool_call": True},
            "minimax-m2.5-free": {"name": "MiniMax M2.5"},
        }},
        {"id": "noverouter", "name": "9Router", "models": {
            "coder-pro": {"name": "Coder Pro", "capabilities": {"tool_call": True}},
        }},
    ],
    "connected": ["opencode", "noverouter"],
}


class ClienteFalso:
    def __init__(self, no_ar=True):
        self.no_ar = no_ar
        self.pasta_ativa = None

    def saude(self, timeout=4.0):
        if not self.no_ar:
            return {"ok": False, "erro": "OpenCode não respondeu", "versao": "", "url": "", "api": ""}
        return {"ok": True, "versao": "2.1.3", "url": "http://127.0.0.1:4096", "erro": "", "api": "v2"}

    def provedores(self):
        if not self.no_ar:
            raise ErroOpenCode("OpenCode não respondeu")
        return PROVEDORES


class ConfigFalsa(dict):
    def get(self, chave, padrao=None):
        return super().get(chave, padrao)


def cfg_padrao(**extra):
    base = dict(empresa_modo_selecao="automatico", empresa_executivos="opencode/deepseek-v4.1-flash-free",
                empresa_avaliacao_max_modelos=6, opencode_modelo="opencode/deepseek-v4.1-flash-free")
    base.update(extra)
    return ConfigFalsa(base)


class TestDescoberta(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.arquivo = Path(self.tmp.name) / "rh.json"

    def tearDown(self):
        self.tmp.cleanup()

    def test_descobrir_normaliza_catalogo(self):
        rh = RH(cfg_padrao(), lambda: ClienteFalso(), arquivo=self.arquivo)
        r = rh.descobrir()
        self.assertTrue(r["ok"])
        self.assertEqual(r["modelos"], 3)
        ids = {m["id"] for m in rh.catalogo()}
        self.assertEqual(ids, {"opencode/deepseek-v4.1-flash-free", "opencode/minimax-m2.5-free",
                               "noverouter/coder-pro"})
        for m in rh.catalogo():
            self.assertTrue(m["catalogado"])
            self.assertTrue(m["conectado"])
            self.assertFalse(m["testado"])   # catálogo não é teste
            self.assertGreater(m["ultima_verificacao"], 0)

    def test_opencode_fora_marca_desatualizado(self):
        rh = RH(cfg_padrao(), lambda: ClienteFalso(), arquivo=self.arquivo)
        rh.descobrir()
        rh._cliente_fn = lambda: ClienteFalso(no_ar=False)
        r = rh.descobrir()
        self.assertFalse(r["ok"])
        self.assertTrue(r["desatualizado"])
        self.assertEqual(r["modelos"], 3)   # último catálogo válido continua visível

    def test_modelo_ausente_fica_desconectado(self):
        rh = RH(cfg_padrao(), lambda: ClienteFalso(), arquivo=self.arquivo)
        rh.descobrir()
        rh._cliente_fn = lambda: type("C", (), {
            "saude": lambda s, timeout=4: {"ok": True, "versao": "2", "url": "", "erro": "", "api": "v2"},
            "provedores": lambda s: {"providers": [PROVEDORES["providers"][0]],
                                     "connected": ["opencode"]},
        })()
        rh.descobrir()
        sumido = rh.obter("noverouter/coder-pro")
        self.assertIsNotNone(sumido)              # fica no histórico
        self.assertFalse(sumido["conectado"])     # mas não consta mais como acessível


class TestSelecao(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.arquivo = Path(self.tmp.name) / "rh.json"
        self.rh = RH(cfg_padrao(), lambda: ClienteFalso(), arquivo=self.arquivo)
        self.rh.descobrir()

    def tearDown(self):
        self.tmp.cleanup()

    def test_fixar_tem_prioridade(self):
        self.rh.fixar("qualidade", "noverouter/coder-pro")
        esc = self.rh.escolher("qualidade")
        self.assertEqual(esc["modelo"], "noverouter/coder-pro")
        self.assertTrue(esc["fixado"])

    def test_fixado_indisponivel_sinaliza(self):
        self.rh.fixar("ceo", "opencode/modelo-que-nao-existe")
        esc = self.rh.escolher("ceo")
        self.assertTrue(esc.get("indisponivel"))

    def test_fixar_invalido_recusa(self):
        with self.assertRaises(ValueError):
            self.rh.fixar("ceo", "modelo com espaço")
        with self.assertRaises(ValueError):
            self.rh.fixar("cargo-inexistente", "opencode/x")

    def test_executivos_fixos_usa_preferido(self):
        self.rh.cfg["empresa_modo_selecao"] = "executivos_fixos"
        esc = self.rh.escolher("ceo")
        self.assertEqual(esc["modelo"], "opencode/deepseek-v4.1-flash-free")
        # funcionário não é executivo: seleção automática
        esc_prog = self.rh.escolher("programador")
        self.assertIn(esc_prog["modelo"], {"opencode/deepseek-v4.1-flash-free",
                                           "opencode/minimax-m2.5-free", "noverouter/coder-pro"})

    def test_executivos_fixos_cai_no_automatico_sem_preferido(self):
        self.rh.cfg["empresa_modo_selecao"] = "executivos_fixos"
        self.rh.cfg["empresa_executivos"] = "opencode/inexistente"
        esc = self.rh.escolher("ceo")
        self.assertIn("seleção automática assumiu", esc["motivo"])

    def test_medido_ganha_de_estimado(self):
        e = self.rh._d["catalogo"]["noverouter/coder-pro"]
        e["avaliacoes"]["programacao"] = {"ok": True, "latencia_s": 2.0, "quando": time.time(),
                                          "tipo": "benchmark"}
        e["testado"] = True
        ranking = self.rh.ranking("programador")
        self.assertEqual(ranking[0]["modelo"], "noverouter/coder-pro")
        self.assertEqual(ranking[0]["fonte"], "medido")

    def test_excluir_evita_modelo(self):
        esc = self.rh.escolher("programador", excluir=["noverouter/coder-pro",
                                                       "opencode/deepseek-v4.1-flash-free"])
        self.assertEqual(esc["modelo"], "opencode/minimax-m2.5-free")


    def test_avaliacao_falha_conta_como_testado_e_rebaixa_nota(self):
        class ClienteAvaliacao(ClienteFalso):
            def criar_sessao(self, titulo):
                return {"id": "sessao-rh"}
            def enviar(self, sessao, texto, agente="", modelo="", esperar=True, timeout=180, sistema=""):
                return {"ok": True, "resposta": "não consegui resolver esta tarefa"}

        cliente = ClienteAvaliacao()
        rh = RH(cfg_padrao(), lambda: cliente, arquivo=self.arquivo)
        rh.descobrir()
        rh.avaliar(modelos=["noverouter/coder-pro"], especialidades=["programacao"])
        entrada = rh.obter("noverouter/coder-pro")
        self.assertTrue(entrada["testado"])
        self.assertEqual(entrada["avaliacao_status"]["programacao"], "falhou")
        self.assertFalse(entrada["avaliacoes"]["programacao"]["ok"])
        nota, fonte = rh._pontuacao(entrada, "programacao")
        self.assertEqual(fonte, "medido")
        self.assertLess(nota, 0)

    def test_fixacoes_independentes_por_cargo(self):
        self.rh.fixar("ceo", "opencode/deepseek-v4.1-flash-free")
        self.rh.fixar("operacoes", "noverouter/coder-pro")
        self.rh.fixar("qualidade", "opencode/minimax-m2.5-free")
        self.assertEqual(self.rh.escolher("ceo")["modelo"], "opencode/deepseek-v4.1-flash-free")
        self.assertEqual(self.rh.escolher("operacoes")["modelo"], "noverouter/coder-pro")
        self.assertEqual(self.rh.escolher("qualidade")["modelo"], "opencode/minimax-m2.5-free")

    def test_aprendizado_persiste(self):
        self.rh.registrar_resultado("noverouter/coder-pro", "programacao", True, 3.0)
        self.rh.registrar_resultado("noverouter/coder-pro", "programacao", False, 5.0)
        outro = RH(cfg_padrao(), lambda: ClienteFalso(), arquivo=self.arquivo)
        uso = outro.obter("noverouter/coder-pro")["uso_real"]["programacao"]
        self.assertEqual(uso["tentativas"], 2)
        self.assertEqual(uso["sucessos"], 1)
        self.assertAlmostEqual(uso["latencia_media_s"], 4.0)


class TestUtilidades(unittest.TestCase):
    def test_extrair_json(self):
        self.assertEqual(_extrair_json('```json\n{"a": 1}\n```'), {"a": 1})
        self.assertEqual(_extrair_json('texto antes {"b": 2} depois'), {"b": 2})
        self.assertIsNone(_extrair_json("sem json"))
        self.assertIsNone(_extrair_json("{quebrado"))

    def test_classificar_falha(self):
        self.assertEqual(classificar_falha("OpenCode recusou a autenticação"), "autenticacao")
        self.assertEqual(classificar_falha("tempo máximo de 900 s esgotado"), "timeout")
        self.assertEqual(classificar_falha("HTTP 429: rate limit"), "limite_uso")
        self.assertEqual(classificar_falha("resposta sem JSON válido"), "formato")
        self.assertEqual(classificar_falha("no such model: x/y"), "indisponivel")
        self.assertEqual(classificar_falha(""), "desconhecida")



class TestFalhasELatencia(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.rh = RH(cfg_padrao(), lambda: ClienteFalso(), arquivo=Path(self.tmp.name) / "rh.json")
        self.rh.descobrir()

    def tearDown(self):
        self.tmp.cleanup()

    def test_falha_de_infraestrutura_nao_conta_contra_o_modelo(self):
        m = "noverouter/coder-pro"
        for erro in ("connection refused", "HTTP 401 autenticação recusada",
                     "429 rate limit", "modelo não encontrado (404)"):
            self.rh.registrar_falha(m, "programacao", erro)
        self.assertNotIn("programacao", self.rh.obter(m)["uso_real"])

    def test_falha_de_qualidade_conta_contra_o_modelo(self):
        m = "noverouter/coder-pro"
        classe = self.rh.registrar_falha(m, "programacao", "JSON em formato inválido", 2.0)
        self.assertEqual(classe, "formato")
        uso = self.rh.obter(m)["uso_real"]["programacao"]
        self.assertEqual((uso["tentativas"], uso["sucessos"]), (1, 0))

    def test_media_de_latencia_ignora_falhas_sem_latencia(self):
        m = "noverouter/coder-pro"
        self.rh.registrar_resultado(m, "programacao", False)           # sem latência
        self.rh.registrar_resultado(m, "programacao", True, 4.0)
        uso = self.rh.obter(m)["uso_real"]["programacao"]
        self.assertAlmostEqual(uso["latencia_media_s"], 4.0)           # antes: 2.0
        self.rh.registrar_resultado(m, "programacao", True, 6.0)
        uso = self.rh.obter(m)["uso_real"]["programacao"]
        self.assertAlmostEqual(uso["latencia_media_s"], 5.0)
        self.assertEqual(uso["tentativas"], 3)
        self.assertEqual(uso["latencia_n"], 2)

    def test_registro_antigo_sem_latencia_n_continua_funcionando(self):
        m = "noverouter/coder-pro"
        self.rh.registrar_resultado(m, "programacao", True, 3.0)
        del self.rh.obter(m)["uso_real"]["programacao"]["latencia_n"]   # simula arquivo da versão anterior
        self.rh.registrar_resultado(m, "programacao", True, 5.0)
        uso = self.rh.obter(m)["uso_real"]["programacao"]
        self.assertAlmostEqual(uso["latencia_media_s"], 4.0)


class TestAmostraEDecaimento(unittest.TestCase):
    """Ranking por taxa com prior e evidência que envelhece."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.rh = RH(cfg_padrao(), lambda: ClienteFalso(), arquivo=Path(self.tmp.name) / "rh.json")
        self.rh.descobrir()

    def _uso(self, modelo, tentativas, sucessos):
        for i in range(tentativas):
            self.rh.registrar_resultado(modelo, "programacao", i < sucessos, 1.0)

    def test_taxa_suavizada_usa_prior(self):
        self.assertAlmostEqual(taxa_suavizada(1, 1), 3 / 5)
        self.assertAlmostEqual(taxa_suavizada(95, 100), 97 / 104)
        self.assertAlmostEqual(taxa_suavizada(0, 0), 0.5)

    def test_um_de_um_nao_vale_mais_que_noventa_e_cinco_de_cem(self):
        pouco, muito = "opencode/minimax-m2.5-free", "opencode/deepseek-v4.1-flash-free"
        self._uso(pouco, 1, 1)
        self._uso(muito, 100, 95)
        n_pouco, _ = self.rh._pontuacao(self.rh.obter(pouco), "programacao")
        n_muito, _ = self.rh._pontuacao(self.rh.obter(muito), "programacao")
        self.assertLess(n_pouco, n_muito)

    def test_muitas_falhas_continuam_pesando(self):
        ruim = "opencode/minimax-m2.5-free"
        self._uso(ruim, 40, 4)
        n_ruim, fonte = self.rh._pontuacao(self.rh.obter(ruim), "programacao")
        self.assertEqual(fonte, "medido")
        self.assertLess(n_ruim, 0)

    def test_uso_real_envelhece(self):
        m = "opencode/deepseek-v4.1-flash-free"
        self._uso(m, 20, 20)
        agora = time.time()
        recente, _ = self.rh._pontuacao(self.rh.obter(m), "programacao")
        with mock.patch.object(rh_mod, "_agora", return_value=agora + 60 * 86400):
            dois_meias_vidas, _ = self.rh._pontuacao(self.rh.obter(m), "programacao")
        with mock.patch.object(rh_mod, "_agora", return_value=agora + 400 * 86400):
            muito_velho, fonte = self.rh._pontuacao(self.rh.obter(m), "programacao")
        self.assertGreater(recente, dois_meias_vidas)
        self.assertEqual(fonte, "documentado")      # evidência expirada: volta a valer só o que o provedor declara
        self.assertLess(muito_velho, dois_meias_vidas)

    def test_avaliacao_antiga_expira(self):
        m = "noverouter/coder-pro"
        e = self.rh._d["catalogo"][m]
        e["avaliacoes"]["programacao"] = {"ok": True, "latencia_s": 1.0, "quando": time.time(), "tipo": "benchmark"}
        fresca, fonte = self.rh._pontuacao(e, "programacao")
        self.assertEqual(fonte, "medido")
        with mock.patch.object(rh_mod, "_agora", return_value=time.time() + 365 * 86400):
            velha, fonte_velha = self.rh._pontuacao(e, "programacao")
        self.assertNotEqual(fonte_velha, "medido")
        self.assertLess(velha, fresca)

    def test_registro_antigo_sem_pesos_continua_funcionando(self):
        m = "noverouter/coder-pro"
        self.rh._d["catalogo"][m]["uso_real"]["programacao"] = {"tentativas": 10, "sucessos": 9, "latencia_media_s": 2.0}
        nota, fonte = self.rh._pontuacao(self.rh.obter(m), "programacao")
        self.assertEqual(fonte, "medido")
        self.rh.registrar_resultado(m, "programacao", True, 2.0)       # migra para o formato com pesos
        uso = self.rh.obter(m)["uso_real"]["programacao"]
        self.assertEqual(uso["tentativas"], 11)
        self.assertAlmostEqual(uso["peso_tentativas"], 11.0)


if __name__ == "__main__":
    unittest.main()
