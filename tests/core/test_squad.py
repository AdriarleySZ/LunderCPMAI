import tempfile,time,zipfile,unittest
from pathlib import Path
from lundercode.core.squad import CoreSquad

class FakeCore:
    def __init__(self): self.seq=0; self.tasks={}
    def models(self): return {"ok":True,"modelos":["arsenal"]}
    def start(self,objective,workspace,model=""):
        self.seq+=1; sid=f"fake{self.seq}"; self.tasks[sid]={"state":"completed","result":"feito","error":""}; return {"id":sid}
    def status(self,sid): return self.tasks.get(sid)
    def cancel(self,sid): return True

class CoreSquadTests(unittest.TestCase):
    def test_runs_workers_sequentially_integrates_and_packages(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); (root/"main.py").write_text("print('ok')",encoding="utf-8")
            core=FakeCore(); squad=CoreSquad({"lab_pasta":d,"core_timeout":5},core)
            start=squad.iniciar("Criar um projeto pequeno",["implementar a função","escrever testes"],pasta=root,modelo="9router/arsenal")
            limite=time.time()+5
            while time.time()<limite and squad.estado()["ativo"]: time.sleep(.02)
            state=squad.estado(); self.assertEqual(state["trabalho"]["estado"],"concluido")
            self.assertEqual(core.seq,3)  # dois trabalhadores + integrador
            pacote=squad.empacotar("zip")
            self.assertTrue(pacote["ok"])
            with zipfile.ZipFile(pacote["arquivo"]) as z:
                self.assertIn("main.py",z.namelist())
                self.assertIn("LunderCode-Esquadrao-Report.json",z.namelist())
    def test_rejects_more_than_six_tasks(self):
        with tempfile.TemporaryDirectory() as d:
            squad=CoreSquad({"lab_pasta":d},FakeCore())
            with self.assertRaises(ValueError): squad.iniciar("Projeto válido",[str(i) for i in range(7)],pasta=Path(d))

if __name__=="__main__": unittest.main()
