import json, tempfile, unittest
from pathlib import Path

from lundercode.cerebro import MemoriaUnificada, SecondBrain
from lundercode.memoria import Memoria
from lundercode.neuronios import RedeNeuronios


class CerebroTest(unittest.TestCase):
    def test_migra_aprende_erro_e_persiste(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = {"pasta_trabalho": d, "memoria_arquivo": str(Path(d, "m.db"))}
            mem = Memoria(cfg)
            mem.criar({"categoria": "erros", "titulo": "Porta do servidor", "conteudo": "usar a porta 8777"})
            def abrir():
                rede = RedeNeuronios(cfg, Path(d, "n.db"))
                nova = MemoriaUnificada(cfg, rede)
                b = SecondBrain(rede, nova)
                nova.cerebro = b
                return b
            brain = abrir()
            self.assertEqual(brain.migrar(), 0)
            antigo = mem.exportar()["itens"][0]["id"]
            self.assertEqual(brain.memoria.obter(antigo)["conteudo"], "usar a porta 8777")
            brain.memoria.atualizar(antigo, {"conteudo": "usar a porta 8777 local"})
            self.assertEqual(brain.rede.obter(antigo)["conteudo"], "usar a porta 8777 local")
            self.assertTrue(brain.memoria.historico(antigo))
            item = {"tipo": "erro", "titulo": "Comando de testes Python", "conteudo": "usou pytest",
                    "correcao": "usar unittest", "tags": ["python", "testes"]}
            self.assertEqual(brain.aprender("Errado, os testes usam unittest", "rode pytest",
                                            lambda p: json.dumps({"itens": [item]})), 1)
            alvo = next(u["id"] for u in brain.contexto("comando de testes python")["usados"] if u["titulo"].startswith("Comando"))
            troca = {"tipo": "fato", "titulo": "Comando de testes Python", "conteudo": "usar nox", "substitui": alvo, "relacionados": [antigo]}
            brain.aprender("Agora os testes python usam nox", "", lambda p: json.dumps({"itens": [troca]}))
            self.assertEqual(brain.rede.obter(alvo)["conteudo"], "usar nox")
            brain.rede.atualizar(alvo, {"conteudo": "usar unittest"})
            def falha(prompt):
                raise RuntimeError("modelo fora do ar")
            brain.aprender_em_segundo_plano("mensagem longa o bastante", "", falha)
            novo = abrir()
            self.assertIn("unittest", novo.contexto("como rodar os testes python?")["texto"])
            novo.memoria.limpar()
            self.assertTrue(Path(d, "n.db.antes-de-limpar").is_file())
            antigo = novo.memoria.criar({"categoria": "erros", "titulo": "Novo", "conteudo": "item"})["id"]
            self.assertTrue(novo.memoria.apagar(antigo))
            self.assertIsNone(abrir().memoria.obter(antigo))
