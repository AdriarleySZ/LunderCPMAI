import tempfile
import unittest
from pathlib import Path

from lundercode.core.tools import WorkspaceTools, ToolError
from lundercode.core.persistence import SessionStore
from lundercode.core.engine import CoreEngine
import time
from unittest import mock
from lundercode.core.model_client import RouterClient
from lundercode.core.session_client import CoreSessionClient

class CoreToolTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.root=Path(self.tmp.name)
        self.tools=WorkspaceTools(self.root)
    def tearDown(self): self.tmp.cleanup()
    def test_write_and_read_file(self):
        result=self.tools.call("write_file",{"path":"src/main.py","content":"print('ok')\n"})
        self.assertTrue(result["ok"])
        read=self.tools.call("read_file",{"path":"src/main.py"})
        self.assertIn("print('ok')",read["content"])
    def test_backup_before_replace(self):
        self.tools.call("write_file",{"path":"a.txt","content":"old"})
        self.tools.call("write_file",{"path":"a.txt","content":"new"})
        self.assertEqual((self.root/".lundercode/backups/default/a.txt").read_text(),"old")
    def test_reject_path_escape(self):
        with self.assertRaises(ToolError): self.tools.call("read_file",{"path":"../outside.txt"})
    def test_reject_unknown_command(self):
        with self.assertRaises(ToolError): self.tools.call("run_command",{"argv":["rm","-rf","."]})
    def test_reject_read_env(self):
        (self.root/".env").write_text("API_KEY=secret")
        with self.assertRaises(ToolError): self.tools.call("read_file",{"path":".env"})
    def test_reject_write_credentials(self):
        with self.assertRaises(ToolError): self.tools.call("write_file",{"path":"credentials.json","content":"{}"})
    def test_install_requires_explicit_approval(self):
        with self.assertRaises(ToolError): self.tools.call("run_command",{"argv":["npm","install","example-package"]})
        approved=WorkspaceTools(self.root,approval_handler=lambda command: False)
        with self.assertRaises(ToolError): approved.call("run_command",{"argv":["npm","install","example-package"]})
    def test_approved_install_runs_without_shell(self):
        class Proc:
            pid=123
            returncode=0
            def poll(self): return 0
            def communicate(self,timeout=None): return (b"ok",b"")
        approved=WorkspaceTools(self.root,approval_handler=lambda command: True)
        with mock.patch("shutil.which",return_value="/usr/bin/npm"), mock.patch("subprocess.Popen",return_value=Proc()) as popen:
            result=approved.call("run_command",{"argv":["npm","install","example-package"]})
        self.assertEqual(result['returncode'],0)
        self.assertFalse(popen.call_args.kwargs['shell'])
    def test_no_shell_execution(self):
        with self.assertRaises(ToolError): self.tools.call("run_command",{"argv":["python","-c","print(1)"]})

class FakeClient:
    def __init__(self): self.calls=0
    def complete(self,messages,tools,timeout=120,model=None,on_token=None):
        self.calls += 1
        if self.calls == 1:
            return ({"content":"","tool_calls":[{"id":"call1","function":{"name":"write_file","arguments":"{\"path\":\"hello.txt\",\"content\":\"hello\"}"}}]},"fake-model")
        return ({"content":"Arquivo criado e verificado.","tool_calls":[]},"fake-model")

class EngineTests(unittest.TestCase):
    def test_engine_executes_tool_and_finishes(self):
        with tempfile.TemporaryDirectory() as d:
            cfg={"core_max_passos":5,"core_timeout":10,"core_model_timeout":10,"core_max_sessoes":2}
            engine=CoreEngine(cfg)
            engine.store=SessionStore(Path(d)/"sessions.db")
            engine.client=FakeClient()
            sid=engine.start("Crie hello.txt",Path(d))["id"]
            limite=time.time()+5
            while time.time()<limite:
                status=engine.status(sid)
                if status["state"] in ("completed","error","limit"): break
                time.sleep(.05)
            self.assertEqual(status["state"],"completed")
            self.assertEqual((Path(d)/"hello.txt").read_text(),"hello")
            self.assertIn("hello.txt",status["files"])
            diff=engine.diff(sid)
            self.assertIn("hello",diff["files"][0]["diff"])
            reverted=engine.rollback(sid)
            self.assertEqual(reverted["state"],"reverted")
            self.assertFalse((Path(d)/"hello.txt").exists())

class ReviewTests(unittest.TestCase):
    def test_accept_marks_reviewed(self):
        with tempfile.TemporaryDirectory() as d:
            cfg={"core_max_passos":3,"core_timeout":10,"core_model_timeout":10,"core_max_sessoes":2}
            engine=CoreEngine(cfg); engine.store=SessionStore(Path(d)/"sessions.db"); engine.client=FakeClient()
            sid=engine.start("Crie arquivo",Path(d))["id"]
            limite=time.time()+5
            while time.time()<limite:
                status=engine.status(sid)
                if status["state"] in ("completed","error","limit"): break
                time.sleep(.05)
            aprovado=engine.accept(sid)
            self.assertTrue(aprovado["reviewed"])




class ApprovalTests(unittest.TestCase):
    def test_pending_approval_can_be_resolved(self):
        with tempfile.TemporaryDirectory() as d:
            engine=CoreEngine({"core_max_passos":3,"core_timeout":10,"core_model_timeout":10})
            engine.store=SessionStore(Path(d)/"sessions.db")
            data={"id":"approve1","workspace":d,"state":"running","events":[],"files":[],"messages":[]}
            engine._save(data); cancel=__import__('threading').Event(); result=[]
            thread=__import__('threading').Thread(target=lambda:result.append(engine._solicitar_aprovacao(data,"approve1",cancel,"npm install demo")))
            thread.start()
            limite=time.time()+2
            while time.time()<limite and not data.get('pending_approval'): time.sleep(.01)
            pedido=data['pending_approval']
            self.assertTrue(engine.approve('approve1',pedido['id'],True))
            thread.join(2)
            self.assertEqual(result,[True])
            self.assertIsNone(data['pending_approval'])

class SessionClientTests(unittest.TestCase):
    def test_general_chat_has_no_workspace_tools(self):
        with tempfile.TemporaryDirectory() as d:
            cfg={"pasta_trabalho":d,"router9_url":"http://127.0.0.1:20128/v1","router9_chave":"k","router9_combo":"arsenal","core_timeout":10,"core_model_timeout":10,"core_max_passos":3}
            client=CoreSessionClient(cfg); seen=[]
            def fake(messages,tools,timeout=120,model=None,on_token=None):
                seen.append(tools); return {"content":"Resposta geral."},"fake"
            client.router.complete=fake
            sid=client.criar_sessao("LunderCode - Chat")['id']
            result=client.enviar(sid,"Oi",timeout=5)
            self.assertEqual(result['resposta'],"Resposta geral.")
            self.assertEqual(seen[0],[])
    def test_chat_session_can_wait_for_install_approval(self):
        with tempfile.TemporaryDirectory() as d:
            cfg={"pasta_trabalho":d,"router9_url":"http://127.0.0.1:20128/v1","router9_chave":"k","router9_combo":"arsenal"}
            client=CoreSessionClient(cfg); cancel=__import__('threading').Event(); pedidos=[]; resultado=[]
            thread=__import__('threading').Thread(target=lambda:resultado.append(client._solicitar_aprovacao('sess',cancel,'npm install pkg',pedidos.append)))
            thread.start(); limite=time.time()+2
            while time.time()<limite and not pedidos: time.sleep(.01)
            self.assertTrue(pedidos)
            resposta=client.responder_permissao('sess',pedidos[0]['id'],'once')
            self.assertTrue(resposta['ok']); thread.join(2); self.assertEqual(resultado,[True])

    def test_chat_session_diff_and_rollback(self):
        import json
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); (root/'main.py').write_text('old\n',encoding='utf-8')
            cfg={"pasta_trabalho":d,"router9_url":"http://127.0.0.1:20128/v1","router9_chave":"k","router9_combo":"arsenal","core_timeout":10,"core_model_timeout":10,"core_max_passos":3}
            client=CoreSessionClient(cfg); calls={'n':0}
            def fake(messages,tools,timeout=120,model=None,on_token=None):
                calls['n']+=1
                if calls['n']==1:
                    return {"tool_calls":[{"id":"c1","type":"function","function":{"name":"write_file","arguments":json.dumps({"path":"main.py","content":"new\n"})}}]},"fake"
                return {"content":"Atualizado."},"fake"
            client.router.complete=fake
            sid=client.criar_sessao('LunderCode - Programação')['id']
            client.enviar(sid,'altere main.py',timeout=5)
            diff=client.diff(sid)
            self.assertIn('old',diff['files'][0]['diff'])
            restored=client.rollback(sid)
            self.assertEqual(restored['restored'],['main.py'])
            self.assertEqual((root/'main.py').read_text(), 'old\n')

    def test_programming_session_gets_workspace_tools(self):
        with tempfile.TemporaryDirectory() as d:
            cfg={"pasta_trabalho":d,"router9_url":"http://127.0.0.1:20128/v1","router9_chave":"k","router9_combo":"arsenal","core_timeout":10,"core_model_timeout":10,"core_max_passos":3}
            client=CoreSessionClient(cfg); seen=[]
            def fake(messages,tools,timeout=120,model=None,on_token=None):
                seen.append([x['function']['name'] for x in tools]); return {"content":"Concluído."},"fake"
            client.router.complete=fake
            sid=client.criar_sessao("LunderCode - Programação")['id']
            client.enviar(sid,"crie um arquivo",timeout=5)
            self.assertIn('write_file',seen[0])

class StreamingClientTests(unittest.TestCase):
    def test_fallback_for_model_without_native_tool_calling(self):
        import io,json,urllib.error
        class Response:
            def __init__(self,data): self.data=data
            def __enter__(self): return self
            def __exit__(self,*a): return False
            def read(self): return self.data
        cfg={"router9_chave":"test-key","router9_url":"http://127.0.0.1:20128/v1","router9_combo":"arsenal"}
        body=json.dumps({"choices":[{"message":{"role":"assistant","content":'{"tool_calls":[{"name":"list_files","arguments":{"path":"."}}]}'}}]}).encode()
        erro=urllib.error.HTTPError("http://local",400,"tools unsupported",{},io.BytesIO(b"unsupported"))
        with mock.patch("urllib.request.urlopen",side_effect=[erro,Response(body)]):
            message,_=RouterClient(cfg).complete([{"role":"user","content":"liste"}],[{"type":"function","function":{"name":"list_files"}}])
        self.assertEqual(message['tool_calls'][0]['function']['name'],'list_files')

    def test_streaming_text_and_tool_calls(self):
        class Response:
            def __enter__(self): return self
            def __exit__(self,*a): return False
            def __iter__(self):
                events=[
                    {"choices":[{"delta":{"content":"Olá "}}]},
                    {"choices":[{"delta":{"tool_calls":[{"index":0,"id":"call_1","function":{"name":"write_file","arguments":"{\"path\":"}}]}}]},
                    {"choices":[{"delta":{"tool_calls":[{"index":0,"function":{"arguments":"\"a.txt\",\"content\":\"ok\"}"}}]}}]},
                ]
                for event in events: yield ("data: "+__import__('json').dumps(event)+"\n").encode()
                yield b"data: [DONE]\n"
        cfg={"router9_chave":"test-key","router9_url":"http://127.0.0.1:20128/v1","router9_combo":"arsenal"}
        tokens=[]
        with mock.patch("urllib.request.urlopen",return_value=Response()):
            message,model=RouterClient(cfg).complete([{"role":"user","content":"crie arquivo"}],[],on_token=tokens.append)
        self.assertEqual(tokens,["Olá "])
        self.assertEqual(message["content"],"Olá ")
        self.assertEqual(message["tool_calls"][0]["function"]["name"],"write_file")
        self.assertIn('"path":"a.txt"',message["tool_calls"][0]["function"]["arguments"])

class StoreTests(unittest.TestCase):
    def test_persist_and_reload(self):
        with tempfile.TemporaryDirectory() as d:
            store=SessionStore(Path(d)/"sessions.db")
            data={"id":"abc","state":"running","events":[]}
            store.save(data)
            self.assertEqual(store.get("abc")["state"],"running")
            self.assertEqual(len(store.list()),1)

if __name__ == "__main__": unittest.main()
