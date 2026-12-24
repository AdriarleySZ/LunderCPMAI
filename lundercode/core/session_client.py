"""Cliente de sessões do LunderCode Core, usando diretamente os modelos configurados."""
import threading, time, uuid
from pathlib import Path
from .model_client import RouterClient, ModelError, limitar_contexto
from . import intencao
from .tools import WorkspaceTools, TOOLS, ToolError, backup_path
from .. import roteador9, seguranca
from .compat import pasta_de_trabalho

class CoreSessionClient:
    def __init__(self, cfg):
        self.cfg=cfg; self.router=RouterClient(cfg); self.pasta_ativa=pasta_de_trabalho(cfg)
        self._lock=threading.RLock(); self._sessions={}; self._cancel={}; self._approvals={}; self._models_cache=None; self._models_at=0.0
    def _model_data(self):
        now=time.monotonic()
        validade=8 if (self._models_cache or {}).get('ok') else 1.5    # falha (9Router ainda acordando) não fica 8 s em cache
        if self._models_cache is None or now-self._models_at>validade:
            self._models_cache=self.router.models(); self._models_at=now
        return self._models_cache
    def configurado(self, timeout=2):
        r=self._model_data(); pedido=self.router.selected_model()
        chave_ok=bool(self.cfg.get('openrouter_chave','')) if pedido.startswith('openrouter/') else True    # chave do 9Router é opcional (REQUIRE_API_KEY=false por padrão)
        ok=(bool(r.get('ok')) or pedido.startswith('openrouter/')) and chave_ok and bool(pedido)
        return {'ok':ok,'api':'LunderCode Core','versao':'nativo','erro':'' if ok else r.get('erro') or 'Configure o 9Router (e a chave de API, se ele exigir).'}
    def saude(self, timeout=2): return self.configurado(timeout)
    def modelos(self):
        r=self._model_data(); return [{'providerID':'9router','modelID':x,'id':x,'name':x} for x in r.get('modelos',[])]
    def provedores(self):
        r=self._model_data(); return {'connected':['9router'] if r.get('ok') else [],'all':[{'id':'9router','name':'9Router','models':[{'id':x,'name':x} for x in r.get('modelos',[])]}] if r.get('ok') else []}
    def router9_injetado(self): return True
    def iniciar_servidor(self, pasta=None):
        r=self.configurado(); return {'ok':r['ok'],'erro':r.get('erro',''),'texto':'O Core não precisa de servidor externo.'}
    def parar_servidor(self): return True
    def criar_sessao(self, titulo='LunderCode', pasta=None, ferramentas=None):
        sid=uuid.uuid4().hex[:16]; root=Path(pasta or self.pasta_ativa or pasta_de_trabalho(self.cfg)).expanduser().resolve()
        if not root.is_dir(): raise ModelError('Workspace não encontrado.')
        nome=str(titulo).casefold()
        # `ferramentas` explícito manda; sem ele vale o título (compatibilidade com Laboratório/Empresa/RH).
        # «Second Brain» é só análise de texto em segundo plano: nunca recebe ferramentas de escrita.
        tools_enabled=bool(ferramentas) if ferramentas is not None else (any(x in nome for x in ('programa','empresa')) or ('lundercode ·' in nome and not any(x in nome for x in ('mente','tradutor','tradução','chamada','second brain'))))
        with self._lock:
            if len(self._sessions)>=100:
                for old in list(self._sessions)[:25]:
                    ev=self._cancel.get(old)
                    if ev and not ev.is_set(): continue
                    self._sessions.pop(old,None); self._cancel.pop(old,None)
            self._sessions[sid]={'title':str(titulo),'root':root,'messages':[],'files':[],'reviewed':False,'tools_enabled':tools_enabled,'read_only':any(x in nome for x in ('analista','segurança','revisor','rh avaliação'))}; self._cancel[sid]=threading.Event()
        return {'id':sid}
    @staticmethod
    def _sistema(s):
        if s.get('tools_enabled'):
            base='Você é um agente da LunderCode One. Trabalhe somente no workspace indicado. Use as ferramentas disponíveis para ler, editar e testar arquivos. Quando o pedido for criar ou alterar um arquivo, GRAVE-O com write_file em vez de colar o código no chat, e só diga que criou depois que a ferramenta confirmar. Não leia segredos, arquivos .env ou credenciais. Não instale dependências nem execute ações destrutivas. Responda em português brasileiro e relate somente ações verificadas.'
            if s.get('read_only'): base+=' Esta sessão é somente leitura: não altere arquivos nem execute comandos.'
            return base+'\nWorkspace: '+str(s['root'])
        return 'Você é um assistente da LunderCode One. Responda em português brasileiro, com clareza e sem inventar ações. Esta sessão não possui ferramentas de acesso ao workspace; não afirme que leu, editou ou executou arquivos.'
    def habilitar_ferramentas(self, sid):
        """Liga as ferramentas de arquivo numa sessão criada só para conversa (ex.: pedido de arquivo no meio do chat)."""
        with self._lock:
            s=self._sessions.get(str(sid))
            if not s: return False
            if s.get('tools_enabled'): return True
            s['tools_enabled']=True
            if s['messages'] and s['messages'][0].get('role')=='system': s['messages'][0]['content']=self._sistema(s)
            return True
    def tem_ferramentas(self, sid):
        with self._lock: s=self._sessions.get(str(sid))
        return bool(s and s.get('tools_enabled'))
    def enviar(self, sid, prompt, agente='', modelo='', esperar=True, timeout=900, on_token=None, on_approval=None, pedido=None):
        # Uma mensagem por vez em cada sessão: se o celular perdeu a conexão no meio da tarefa e a pessoa reenviou,
        # a nova mensagem espera a anterior terminar em vez de embaralhar o histórico.
        with self._lock:
            s=self._sessions.get(str(sid))
            trava=s.setdefault('trava',threading.Lock()) if s else None
        if trava is None: return self._enviar(sid,prompt,agente,modelo,esperar,timeout,on_token,on_approval,pedido)
        with trava: return self._enviar(sid,prompt,agente,modelo,esperar,timeout,on_token,on_approval,pedido)
    def _enviar(self, sid, prompt, agente='', modelo='', esperar=True, timeout=900, on_token=None, on_approval=None, pedido=None):
        with self._lock:
            s=self._sessions.get(str(sid)); cancel=self._cancel.get(str(sid))
        if not s: raise ModelError('Sessão não encontrada; crie uma nova conversa.')
        if cancel.is_set(): raise ModelError('Sessão cancelada.')
        timeout=min(float(timeout),max(60,min(int(self.cfg.get('core_total_timeout',1800)),14400)))
        msgs=s['messages']
        if not msgs: msgs.append({'role':'system','content':self._sistema(s)})
        msgs.append({'role':'user','content':str(prompt)})
        tools=WorkspaceTools(s['root'],int(self.cfg.get('core_timeout',90)),cancel,backup_path(s['root'],'sessions-'+str(sid)),seguranca.segredos_config(self.cfg),approval_handler=lambda cmd:self._solicitar_aprovacao(str(sid),cancel,cmd,on_approval))
        tool_defs=TOOLS if s.get('tools_enabled') else []
        written=[]; used_tools=[]
        if s.get('read_only'):
            tool_defs=[t for t in tool_defs if t.get('function',{}).get('name') not in ('write_file','run_command')]
        # O pedido do usuário (sem as instruções embutidas no prompt) diz se a tarefa é «crie/altere um arquivo».
        pedido_usuario=str(pedido if pedido is not None else prompt)
        quer_arquivo=any(t.get('function',{}).get('name')=='write_file' for t in tool_defs) and intencao.pede_arquivo(pedido_usuario)
        lembretes=0; ultimo_codigo=''
        def emitir(trecho):
            if on_token and trecho:
                try: on_token(trecho)
                except Exception: pass
        def registrar(rel):
            if rel not in written: written.append(rel)
            if rel not in s['files']: s['files'].append(rel)
            s['reviewed']=False
        import json
        limite=max(1,min(int(self.cfg.get('core_max_passos',30)),60)); inicio=time.monotonic(); model=''; texto=''
        for _ in range(limite):
            if cancel.is_set(): raise ModelError('Sessão cancelada.')
            decorrido=time.monotonic()-inicio
            if decorrido>=timeout: raise ModelError(f'Tarefa excedeu {timeout} segundos.')
            restante=max(5,int(timeout-decorrido))
            msgs=limitar_contexto(msgs)
            s['messages']=msgs
            # Enquanto ainda dá para insistir, segura o texto da resposta: se o modelo só mostrou o código (sem gravar),
            # essa resposta é descartada e a pessoa não vê o mesmo código colado várias vezes no chat.
            segurar=bool(on_token) and quer_arquivo and not written and lembretes<2
            retido=[]
            msg,model=self.router.complete(msgs,tool_defs,timeout=min(int(self.cfg.get('core_model_timeout',120)),restante),model=model or None,on_token=(retido.append if segurar else on_token))
            calls=msg.get('tool_calls') or []; msgs.append({'role':'assistant','content':msg.get('content') or '',**({'tool_calls':calls} if calls else {})})
            if not calls:
                texto=str(msg.get('content') or '').strip()
                if '```' in texto: ultimo_codigo=texto
                if quer_arquivo and not written and lembretes<2:
                    # O modelo mostrou o código em vez de gravar o arquivo: pede de novo, em vez de dar a tarefa por feita.
                    lembretes+=1
                    msgs.append({'role':'user','content':intencao.LEMBRETE_FERRAMENTA})
                    continue
                for t in retido: emitir(t)
                break
            for t in retido: emitir(t)
            for call in calls:
                if cancel.is_set(): raise ModelError('Sessão cancelada.')
                fn=call.get('function') or {}; name=fn.get('name')
                if name and name not in used_tools: used_tools.append(name)
                try:
                    try: args=json.loads(fn.get('arguments') or '{}')
                    except ValueError: raise ToolError('Os argumentos da ferramenta não são um JSON válido (a resposta pode ter sido cortada por ser longa demais). Chame a ferramenta de novo com o conteúdo completo, dividindo em arquivos menores se preciso.')
                    if not isinstance(args,dict): raise ToolError('Os argumentos da ferramenta precisam ser um objeto JSON.')
                    result=tools.call(name,args)
                    if name=='write_file' and result.get('ok') and result.get('path'): registrar(result['path'])
                except (ValueError,ToolError) as e: result={'error':str(e)}
                msgs.append({'role':'tool','tool_call_id':call.get('id',''),'content':json.dumps(result,ensure_ascii=False)[:16000]})
        else: texto='Limite de etapas do agente atingido; a sessão pode continuar.'
        if not texto: texto='O modelo encerrou sem texto de resposta.'
        if quer_arquivo and not written and not cancel.is_set():
            # Último recurso: o modelo insistiu em responder só com texto. Grava os blocos de código pelo MESMO write_file
            # (mesmas travas e backup) e conta ao usuário exatamente o que aconteceu.
            salvos=[]
            for rel,conteudo in intencao.extrair_blocos(ultimo_codigo or texto,pedido_usuario):
                try: res=tools.call('write_file',{'path':rel,'content':conteudo})
                except ToolError: continue
                if res.get('ok') and res.get('path'): registrar(res['path']); salvos.append(res['path'])
            nota=('\n\nSalvei automaticamente '+', '.join(salvos)+': o modelo devolveu o código em texto e não chamou write_file.') if salvos else '\n\nNenhum arquivo foi gravado: o modelo não chamou write_file. Tente de novo ou escolha outro modelo/combo.'
            texto+=nota; emitir(nota)
        return {'resposta':texto,'modelo':model,'chamadas':len(used_tools),'ferramentas':used_tools,'arquivos':([] if s.get('reviewed') else list(s.get('files') or [])),'tokens':0,'duracao_s':round(time.monotonic()-inicio,2)}
    def diff(self,sid):
        import difflib
        s=self._sessions.get(str(sid))
        if not s: return None
        root=s['root']; backup=backup_path(root,'sessions-'+str(sid)); files=[]
        for rel in s.get('files',[]):
            try:
                target=(root/rel).resolve(); target.relative_to(root.resolve())
                original=backup/rel
                old=original.read_text(encoding='utf-8',errors='replace').splitlines(True) if original.is_file() else []
                new=target.read_text(encoding='utf-8',errors='replace').splitlines(True) if target.is_file() else []
                diff=seguranca.redigir(''.join(difflib.unified_diff(old,new,fromfile=(rel+' (original)' if original.is_file() else '/dev/null'),tofile=rel)),seguranca.segredos_config(self.cfg))
                files.append({'path':rel,'diff':diff[:30000],'novo':not original.is_file()})
            except (OSError,ValueError): continue
        return {'id':str(sid),'files':files,'reviewed':bool(s.get('reviewed'))}
    def accept(self,sid):
        s=self._sessions.get(str(sid))
        if not s: return None
        root=s['root']; backup=backup_path(root,'sessions-'+str(sid))
        for rel in s.get('files',[]):
            target=(root/rel).resolve()
            try: target.relative_to(root.resolve())
            except ValueError: continue
            original=backup/rel
            if target.is_file():
                original.parent.mkdir(parents=True,exist_ok=True); original.write_bytes(target.read_bytes())
            else: original.unlink(missing_ok=True)
        s['reviewed']=True
        return {'ok':True,'reviewed':True,'files':list(s.get('files') or [])}
    def rollback(self,sid):
        s=self._sessions.get(str(sid))
        if not s: return None
        root=s['root']; backup=backup_path(root,'sessions-'+str(sid)); restored=[]
        for rel in list(s.get('files') or []):
            target=(root/rel).resolve()
            try: target.relative_to(root.resolve())
            except ValueError: continue
            original=backup/rel
            if original.is_file(): target.parent.mkdir(parents=True,exist_ok=True); target.write_bytes(original.read_bytes()); restored.append(rel)
            elif target.is_file(): target.unlink(); restored.append(rel)
        s['reviewed']=True; s['files']=[]
        return {'ok':True,'restored':restored}
    def abortar(self,sid):
        with self._lock:
            ev=self._cancel.get(str(sid))
            if ev: ev.set(); return True
        return False
    def _solicitar_aprovacao(self,sid,cancel,comando,on_approval):
        if not on_approval: return False
        aid=uuid.uuid4().hex[:10]; ev=threading.Event()
        with self._lock: self._approvals[(sid,aid)]={'event':ev,'approved':False}
        try: on_approval({'id':aid,'comando':str(comando)[:500]})
        except Exception:
            with self._lock: self._approvals.pop((sid,aid),None)
            return False
        limite=time.monotonic()+180
        while time.monotonic()<limite and not cancel.is_set():
            if ev.wait(.25): break
        with self._lock: item=self._approvals.pop((sid,aid),None)
        return bool(item and item.get('approved') and not cancel.is_set())
    def responder_permissao(self,sid,approval_id,decision):
        with self._lock: item=self._approvals.get((str(sid),str(approval_id)))
        if not item: return {'ok':False,'erro':'pedido de permissão não encontrado'}
        item['approved']=decision in ('once','allow',True)
        item['event'].set()
        return {'ok':True,'permitida':item['approved']}
    def ouvir_eventos(self, callback, parar):
        while not parar.wait(.5): pass
