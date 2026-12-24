"""Agente autônomo do LunderCode: planeja, usa ferramentas, observa e valida."""
import json, threading, time, uuid
from pathlib import Path

from ..config import pasta_dados
from .. import seguranca
from .model_client import RouterClient, ModelError, limitar_contexto
from .tools import WorkspaceTools, TOOLS, ToolError, backup_path
from .persistence import SessionStore
from . import intencao

SYSTEM = """Você é o agente de programação do LunderCode One. Trabalhe no workspace fornecido. Primeiro inspecione a estrutura e planeje; depois implemente com ferramentas, rode testes e corrija erros. Não afirme que executou algo sem resultado de ferramenta. Não leia segredos, arquivos .env, chaves ou diretórios privados. Não tente escapar do workspace. Use ferramentas para ações reais. Prefira mudanças pequenas e verificáveis. Não instale dependências nem execute comandos destrutivos sem pedir aprovação: neste motor, comandos permitidos são apenas inspeção, build e testes. Se precisar de instalação, explique e pare aguardando o usuário. Ao concluir, resuma arquivos alterados, testes e limitações em português brasileiro."""

class CoreEngine:
    def __init__(self,cfg,registro=None):
        self.cfg=cfg; self.registro=registro; self.client=RouterClient(cfg)
        self.store=SessionStore(pasta_dados()/"core"/"sessions.sqlite3")
        self.lock=threading.RLock(); self.threads={}; self.cancel_events={}; self.live={}; self.approval_events={}
        self._models_cache = None; self._models_cache_at = 0.0
        # Uma execução ativa no momento do fechamento não é marcada como sucesso.
        for old in self.store.list(200):
            if old.get("state") in ("queued", "running"):
                old["state"] = "interrupted"
                old["pending_approval"] = None
                old["error"] = "O aplicativo foi encerrado durante esta tarefa. Você pode retomá-la."
                old.setdefault("events", []).append({"time":time.time(),"type":"interrupted","text":old["error"]})
                self.store.save(old)
    def start(self, objective, workspace, model=""):
        objective=str(objective or "").strip()
        if not objective: raise ValueError("Informe o objetivo da tarefa.")
        root=Path(workspace).expanduser().resolve()
        if not root.is_dir(): raise ValueError("Workspace não existe.")
        with self.lock:
            ativos=sum(1 for item in self.store.list(200) if item.get("state") in ("queued","running"))
            limite=max(1,min(int(self.cfg.get("core_max_sessoes",4)),12))
            if ativos>=limite: raise ValueError(f"Limite de {limite} tarefas simultâneas atingido.")
            sid=uuid.uuid4().hex[:12]
            data={"id":sid,"objective":objective[:12000],"workspace":str(root),"state":"queued","created":time.time(),"updated":time.time(),"model":"","model_override":str(model or "").strip(),"steps":0,"events":[],"result":"","error":"","files":[],"reviewed":False,"pending_approval":None,
                  "messages":[{"role":"system","content":SYSTEM+"\nWorkspace: "+str(root)},{"role":"user","content":objective[:12000]}]}
            self._save(data)
            cancel=threading.Event(); self.cancel_events[sid]=cancel
            th=threading.Thread(target=self._run,args=(sid,cancel),daemon=True,name="lundercode-core-"+sid)
            self.threads[sid]=th; th.start()
            return self.status(sid)
    def _save(self,d):
        d["updated"]=time.time(); self.store.save(d)
        with self.lock: self.live[d["id"]]=d
    def _event(self,d,kind,text,extra=None):
        texto=seguranca.redigir(str(text), seguranca.segredos_config(self.cfg))
        ev={"time":time.time(),"type":kind,"text":texto[:2000]}
        if extra:
            try: ev["data"]=json.loads(seguranca.redigir(json.dumps(extra,ensure_ascii=False),seguranca.segredos_config(self.cfg)))
            except (ValueError,TypeError): ev["data"]={"redigido":True}
        d["events"].append(ev); d["events"]=d["events"][-300:]; self._save(d)
    def _solicitar_aprovacao(self,d,sid,cancel,comando):
        aid=uuid.uuid4().hex[:10]; ev=threading.Event()
        pedido={"id":aid,"comando":str(comando)[:500],"estado":"aguardando","criado":time.time()}
        with self.lock: self.approval_events[(sid,aid)]={"event":ev,"approved":False}
        d["pending_approval"]=pedido; self._event(d,"approval_required","O agente solicitou autorização para instalar dependências.",pedido)
        deadline=time.monotonic()+180
        while time.monotonic()<deadline and not cancel.is_set():
            if ev.wait(.25): break
        with self.lock: result=self.approval_events.pop((sid,aid),None)
        aprovado=bool(result and result.get("approved") and not cancel.is_set())
        d["pending_approval"]=None
        self._event(d,"approval_result","Instalação autorizada." if aprovado else "Instalação recusada ou expirada.",{"approval_id":aid,"approved":aprovado})
        return aprovado
    def approve(self,sid,approval_id,approved):
        with self.lock: item=self.approval_events.get((str(sid),str(approval_id)))
        if not item: return False
        item["approved"]=bool(approved); item["event"].set(); return True
    def _run(self,sid,cancel):
        d=self.store.get(sid); tools=WorkspaceTools(Path(d["workspace"]),int(self.cfg.get("core_timeout",90)),cancel,backup_path(Path(d["workspace"]),sid),seguranca.segredos_config(self.cfg),approval_handler=lambda cmd:self._solicitar_aprovacao(d,sid,cancel,cmd))
        messages=d.get("messages") or [{"role":"system","content":SYSTEM+"\nWorkspace: "+str(tools.root)}, {"role":"user","content":d["objective"]}]
        max_steps=max(1,min(int(self.cfg.get("core_max_passos",30)),80))
        total_timeout=max(60,min(int(self.cfg.get("core_total_timeout",1800)),14400))
        inicio_total=time.monotonic()
        lembretes=0
        try:
            d["state"]="running"; self._event(d,"state","Agente iniciado; analisando o projeto.")
            for step in range(max_steps):
                if cancel.is_set(): d["state"]="cancelled"; self._event(d,"state","Tarefa cancelada pelo usuário."); return
                if time.monotonic()-inicio_total>=total_timeout:
                    d["state"]="limit"; d["error"]=f"Tempo total limite de {total_timeout} segundos atingido."; self._event(d,"limit",d["error"]); return
                d["steps"]=step+1; self._save(d)
                messages=limitar_contexto(messages)
                d["messages"]=messages; self._save(d)
                message,model=self.client.complete(messages,TOOLS,timeout=int(self.cfg.get("core_model_timeout",120)),model=d.get("model_override") or None,on_token=lambda token:self._event(d,"token",token))
                if cancel.is_set(): d["state"]="cancelled"; self._event(d,"state","Tarefa cancelada pelo usuário."); return
                d["model"]=model
                tool_calls=message.get("tool_calls") or []
                content=message.get("content") or ""
                assistant={"role":"assistant","content":content}
                if tool_calls: assistant["tool_calls"]=tool_calls
                messages.append(assistant); d["messages"] = messages; self._save(d)
                if not tool_calls:
                    if not d["files"] and lembretes<2 and intencao.pede_arquivo(d["objective"]):
                        # Pediram um arquivo e o modelo só respondeu em texto: insiste antes de dar a tarefa por concluída.
                        lembretes+=1
                        messages.append({"role":"user","content":intencao.LEMBRETE_FERRAMENTA}); d["messages"]=messages
                        self._event(d,"nudge","O modelo respondeu sem gravar o arquivo; pedi para usar write_file.")
                        continue
                    d["result"]=str(content); d["state"]="completed"
                    self._event(d,"completed",content or "O modelo encerrou sem texto.")
                    return
                for call in tool_calls:
                    if cancel.is_set(): break
                    fn=call.get("function") or {}; name=fn.get("name")
                    try: args=json.loads(fn.get("arguments") or "{}")
                    except ValueError: args={}
                    self._event(d,"tool",f"Executando {name}.",{"tool":name})
                    try:
                        result=tools.call(name,args)
                    except ToolError as exc: result={"error":str(exc)}
                    messages.append({"role":"tool","tool_call_id":call.get("id",""),"content":json.dumps(result,ensure_ascii=False)[:16000]})
                    d["messages"] = messages; self._save(d)
                    if name in ("write_file",) and result.get("ok"):
                        rel=result.get("path");
                        if rel and rel not in d["files"]: d["files"].append(rel)
                    self._event(d,"tool_result",f"{name}: concluído" if not result.get("error") else f"{name}: {result['error']}",{"result":result})
            d["state"]="limit"; d["result"]="Limite de etapas atingido. A tarefa pode ser continuada em uma nova execução."; self._event(d,"limit",d["result"])
        except ModelError as exc:
            d["state"]="error"; d["error"]=str(exc); self._event(d,"error",str(exc))
        except Exception as exc:
            d["state"]="error"; d["error"]=f"Falha interna: {type(exc).__name__}: {exc}"; self._event(d,"error",d["error"])
        finally:
            self._save(d)
            with self.lock:
                self.threads.pop(sid,None)
                self.cancel_events.pop(sid,None)
                for key in [k for k in self.approval_events if k[0]==sid]: self.approval_events.pop(key,None)
    def status(self,sid):
        with self.lock: d=self.live.get(sid)
        if d is None: d=self.store.get(sid)
        return d
    def list(self): return self.store.list()
    def resume(self,sid):
        with self.lock:
            d=self.store.get(sid)
            if not d or d.get("state") not in ("interrupted","limit","error"):
                return None
            ativos=sum(1 for item in self.store.list(200) if item.get("state") in ("queued","running"))
            limite=max(1,min(int(self.cfg.get("core_max_sessoes",4)),12))
            if ativos>=limite: raise ValueError(f"Limite de {limite} tarefas simultâneas atingido.")
            if not d.get("messages"): return None
            msgs=d["messages"]
            if msgs and msgs[-1].get("role")=="assistant" and msgs[-1].get("tool_calls"):
                calls=msgs[-1]["tool_calls"]; existentes={m.get("tool_call_id") for m in msgs if m.get("role")=="tool"}
                for call in calls:
                    if call.get("id") not in existentes:
                        msgs.append({"role":"tool","tool_call_id":call.get("id",""),"content":json.dumps({"warning":"A execução anterior foi interrompida durante esta ferramenta. Não presuma sucesso nem repita ações sem antes inspecionar os arquivos e o estado atual."},ensure_ascii=False)})
                d["messages"]=msgs
            cancel=threading.Event(); self.cancel_events[sid]=cancel
            d["state"]="queued"; d["error"]=""; d["pending_approval"]=None
            self._event(d,"state","Retomando a partir do último checkpoint de conversa.")
            th=threading.Thread(target=self._run,args=(sid,cancel),daemon=True,name="lundercode-core-"+sid)
            self.threads[sid]=th; th.start()
            return self.status(sid)
    def cancel(self,sid):
        with self.lock: ev=self.cancel_events.get(sid)
        if ev: ev.set(); return True
        d=self.store.get(sid)
        if d and d.get("state") in ("queued","running"): return False
        return False
    def diff(self,sid):
        import difflib
        d=self.store.get(sid)
        if not d: return None
        root=Path(d["workspace"]); backup=backup_path(root,sid); out=[]
        for rel in d.get("files",[]):
            try:
                target=(root/rel).resolve(); target.relative_to(root.resolve())
                before=backup/rel
                old=before.read_text(encoding="utf-8",errors="replace").splitlines(True) if before.is_file() else []
                new=target.read_text(encoding="utf-8",errors="replace").splitlines(True) if target.is_file() else []
                diff=seguranca.redigir("".join(difflib.unified_diff(old,new,fromfile=(rel+" (original)" if before.is_file() else "/dev/null"),tofile=rel)),seguranca.segredos_config(self.cfg))
                out.append({"path":rel,"diff":diff[:30000],"novo":not before.is_file()})
            except (OSError,ValueError): continue
        return {"id":sid,"state":d.get("state"),"reviewed":bool(d.get("reviewed")),"files":out}
    def accept(self,sid):
        d=self.store.get(sid)
        if not d or d.get("state") not in ("completed","limit","error","cancelled"): return None
        root=Path(d["workspace"]); backup=backup_path(root,sid)
        for rel in d.get("files",[]):
            target=(root/rel).resolve()
            try: target.relative_to(root.resolve())
            except ValueError: continue
            original=backup/rel
            if target.is_file(): original.parent.mkdir(parents=True,exist_ok=True); original.write_bytes(target.read_bytes())
            else: original.unlink(missing_ok=True)
        d["reviewed"]=True; d.setdefault("events",[]).append({"time":time.time(),"type":"reviewed","text":"Alterações revisadas e mantidas pelo usuário."}); self._save(d)
        return self.status(sid)
    def rollback(self,sid):
        d=self.store.get(sid)
        if not d or d.get("state") not in ("completed","limit","error","cancelled"): return None
        root=Path(d["workspace"]); backup=backup_path(root,sid); restored=[]
        for rel in d.get("files",[]):
            target=(root/rel).resolve()
            try: target.relative_to(root.resolve())
            except ValueError: continue
            original=backup/rel
            if original.is_file():
                target.parent.mkdir(parents=True,exist_ok=True); target.write_bytes(original.read_bytes()); restored.append(rel)
            elif target.is_file(): target.unlink(); restored.append(rel)
        d["state"]="reverted"; d["reviewed"]=True; d["result"]="Alterações revertidas: "+", ".join(restored); d.setdefault("events",[]).append({"time":time.time(),"type":"reverted","text":d["result"]}); self._save(d)
        return self.status(sid)
    def models(self):
        now = time.monotonic()
        validade = 8 if (self._models_cache or {}).get("ok") else 1.5     # falha não fica em cache por 8 s
        if self._models_cache is not None and now - self._models_cache_at < validade:
            return self._models_cache
        self._models_cache = self.client.models()
        self._models_cache_at = now
        return self._models_cache
