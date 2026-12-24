"""Esquadrão nativo do LunderCode: trabalhadores Core sequenciais no mesmo workspace."""
import threading,time,uuid,zipfile,shlex,json,hashlib
from pathlib import Path
from .tools import IGNORE, sensitive
from .. import seguranca

class CoreSquad:
    def __init__(self,cfg,core,lab=None,registro=None):
        self.cfg=cfg; self.core=core; self.lab=lab; self.registro=registro
        self._lock=threading.RLock(); self._cancel=threading.Event(); self._thread=None
        self._work=None; self._history=[]
    def disponivel(self):
        models=self.core.models(); return {'ok':bool(models.get('ok')),'motor':'LunderCode Core','provedor':'9Router','terminal_ok':True,'desktop':'','max_tarefas':6,'max_tentativas':1,'max_terminais':1,'erro':models.get('erro','')}
    def iniciar(self,objetivo,tarefas,pasta=None,modelo='',comando_final='',tentativas=1):
        with self._lock:
            if self._work and self._work['estado'] in ('preparando','executando','integrando','verificando'): raise ValueError('já existe um esquadrão rodando; espere terminar ou pare o atual')
            textos=[str(x.get('texto') if isinstance(x,dict) else x or '').strip() for x in (tarefas or [])]
            textos=[x[:4000] for x in textos if x]
            if not textos: raise ValueError('escreva pelo menos uma tarefa, uma por linha')
            if len(textos)>6: raise ValueError('no máximo 6 tarefas')
            root=Path(pasta or self.cfg.get('lab_pasta') or '.').expanduser().resolve()
            if not root.is_dir(): raise ValueError('a pasta do projeto não existe')
            self._cancel.clear(); wid=uuid.uuid4().hex[:10]
            self._work={'id':wid,'objetivo':str(objetivo)[:8000],'pasta':str(root),'estado':'preparando','criado':time.time(),'inicio':time.time(),'fim':0,'tarefas':[{'id':f't{i+1}','titulo':f'Trabalhador {i+1}','texto':x,'estado':'aguardando','codigo':None,'log':'','erro':'','core_id':''} for i,x in enumerate(textos)],'total':len(textos),'concluidas':0,'erro':'','comando_final':str(comando_final or ''),'modelo':str(modelo or ''),'teste':None,'integrador':None,'pacote':None}
            self._thread=threading.Thread(target=self._run,daemon=True,name='lundercode-core-squad'); self._thread.start()
            return self.estado()['trabalho']
    def _run(self):
        w=self._work; w['estado']='executando'
        for item in w['tarefas']:
            if self._cancel.is_set(): item['estado']='cancelado'; continue
            item['estado']='executando'
            prompt=(f"Você é o trabalhador {item['titulo']} do Esquadrão LunderCode.\nObjetivo geral: {w['objetivo']}\n\n"+item['texto']+"\n\nImplemente a tarefa no workspace, inspecione o projeto antes de editar, rode testes adequados e relate arquivos e resultados reais.")
            try:
                r=self.core.start(prompt,Path(w['pasta']),model=str(w.get('modelo') or ''));  item['core_id']=r['id']
                while not self._cancel.is_set():
                    d=self.core.status(r['id'])
                    if d and d.get('state') not in ('queued','running'): break
                    time.sleep(.5)
                if self._cancel.is_set(): self.core.cancel(r['id']); item['estado']='cancelado'; continue
                d=self.core.status(r['id']) or {}; item['log']=str(d.get('result') or '')[-12000:]; item['erro']=str(d.get('error') or ''); item['arquivos']=list(d.get('files') or [])
                item['estado']='concluido' if d.get('state')=='completed' else 'falhou'; item['codigo']=0 if item['estado']=='concluido' else 1
            except Exception as e: item['estado']='falhou'; item['erro']=str(e)[:1000]; item['codigo']=1
            w['concluidas']=sum(1 for x in w['tarefas'] if x['estado']=='concluido')
        if self._cancel.is_set():
            w['estado']='cancelado'
        elif all(x['estado']=='concluido' for x in w['tarefas']):
            w['estado']='integrando'
            resumo='\n\n'.join(f"{x['titulo']} ({x['estado']}): {x.get('log','')[-2500:]}" for x in w['tarefas'])
            prompt=("Você é o integrador final do LunderCode. Inspecione o workspace e os arquivos realmente alterados. "
                    "Reconcilie conflitos, verifique se as tarefas foram integradas corretamente e rode testes adequados. "
                    "Não apague nem enfraqueça testes. Relate arquivos, verificações executadas e pendências.\n\n"
                    f"Objetivo: {w['objetivo']}\n\nResultados dos trabalhadores:\n{resumo}")
            try:
                r=self.core.start(prompt,Path(w['pasta']),model=str(w.get('modelo') or ''))
                w['integrador']={'id':r['id'],'estado':'executando'}
                while not self._cancel.is_set():
                    d=self.core.status(r['id'])
                    if d and d.get('state') not in ('queued','running'): break
                    time.sleep(.5)
                d=self.core.status(r['id']) or {}
                w['integrador']={'id':r['id'],'estado':d.get('state'),'resultado':d.get('result',''),'erro':d.get('error','')}
                if self._cancel.is_set() or d.get('state')=='cancelled': w['estado']='cancelado'
                elif d.get('state')!='completed': w['estado']='falhou'; w['erro']='A integração final não foi concluída.'
                else: w['estado']='verificando'
            except Exception as e:
                w['estado']='falhou'; w['erro']='Falha na integração final: '+str(e)[:500]
            if w['estado']=='verificando':
                from .tools import WorkspaceTools
                try:
                    comando=w.get('comando_final') or self._detectar_teste(Path(w['pasta']))
                    if not comando:
                        w['teste']={'executado':False,'ok':None,'aviso':'Nenhum teste automático foi detectado.'}
                        comando=''
                    if comando:
                        w['comando_final']=comando
                        cmd=shlex.split(comando,posix=True)
                        result=WorkspaceTools(Path(w['pasta']),int(self.cfg.get('core_timeout',90)),self._cancel,secrets=seguranca.segredos_config(self.cfg)).call('run_command',{'argv':cmd})
                    if comando:
                        w['teste']={'executado':True,'ok':result.get('returncode')==0,'returncode':result.get('returncode'),'comando':comando,'stdout':result.get('stdout','')[-8000:],'stderr':result.get('stderr','')[-8000:]}
                        if not w['teste']['ok']: w['estado']='revisar'; w['erro']='A verificação final retornou erro.'
                except Exception as e:
                    w['teste']={'executado':False,'ok':False,'erro':str(e)[:500]}; w['estado']='revisar'; w['erro']='A verificação final não pôde ser executada.'
            elif w['estado']=='verificando':
                w['teste']={'executado':False,'ok':None,'aviso':'Nenhum comando de verificação foi informado.'}
            if w['estado']=='verificando': w['estado']='concluido'
        else:
            w['estado']='falhou'; w['erro']='Uma ou mais tarefas não foram concluídas.'
        w['fim']=time.time(); self._history.insert(0,dict(w)); self._history=self._history[:6]
    @staticmethod
    def _detectar_teste(root):
        if (root/"tests").is_dir() and any((root/"tests").glob("test_*.py")):
            return 'python -m unittest discover -s tests -p "test_*.py"'
        if (root/"pytest.ini").is_file() or (root/"pyproject.toml").is_file() and (root/"tests").is_dir():
            return "pytest -q"
        if (root/"package.json").is_file(): return "npm test"
        if (root/"gradlew").is_file(): return "./gradlew test"
        return ""

    def parar(self):
        if not self._work or self._work.get('estado') not in ('preparando','executando','integrando','verificando'): return False
        self._cancel.set()
        for x in self._work['tarefas']:
            if x.get('core_id'): self.core.cancel(x['core_id'])
        self._work['estado']='cancelado'; return True
    def estado(self):
        with self._lock:
            w=self._work
            if w:
                for x in w['tarefas']:
                    if x.get('core_id') and x['estado']=='executando':
                        d=self.core.status(x['core_id'])
                        if d and d.get('state') not in ('queued','running'):
                            x['estado']='concluido' if d.get('state')=='completed' else 'falhou'; x['log']=d.get('result',''); x['erro']=d.get('error',''); x['arquivos']=list(d.get('files') or [])
                work=dict(w); work['tarefas']=[dict(x) for x in w['tarefas']]
            else: work=None
            return {**self.disponivel(),'trabalho':work,'historico':self._history[:6],'ativo':bool(w and w['estado'] in ('preparando','executando','integrando','verificando'))}
    def fechar(self): self.parar()
    def abrir_desktop(self,*a,**k): raise ValueError('O LunderCode Core não depende de aplicativo Desktop externo.')
    def empacotar(self,formato='zip'):
        import shutil
        w=self._work
        if not w: raise ValueError('não há trabalho para empacotar')
        root=Path(w['pasta']); entrega=root/'.lundercode'/'entrega'; entrega.mkdir(parents=True,exist_ok=True)
        itens=[]
        for p in root.rglob('*'):
            rel=p.relative_to(root)
            if not p.is_file() or any(part in IGNORE for part in rel.parts): continue
            if p.is_symlink() or sensitive(rel): continue
            itens.append(p)
        relatorio={"produto":"LunderCode Core Esquadrão","id":w['id'],"objetivo":w['objetivo'],"estado":w['estado'],
                   "criado":w['criado'],"fim":w.get('fim'),"tarefas":[{"id":x['id'],"titulo":x['titulo'],"estado":x['estado'],"arquivos":x.get('arquivos',[]),"resultado":x.get('log',''),"erro":x.get('erro','')} for x in w['tarefas']],
                   "integrador":w.get('integrador'),"teste":w.get('teste'),"comando_final":w.get('comando_final')}
        relatorio_json=seguranca.redigir(json.dumps(relatorio,ensure_ascii=False,indent=2),seguranca.segredos_config(self.cfg))
        if formato=='pasta':
            out=entrega/f"esquadrao-{w['id']}"; shutil.rmtree(out,ignore_errors=True); out.mkdir(parents=True)
            for p in itens:
                rel=p.relative_to(root); dest=out/rel; dest.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(p,dest)
            (out/'LunderCode-Esquadrao-Report.json').write_text(relatorio_json,encoding='utf-8')
            bytes_out=sum(p.stat().st_size for p in out.rglob('*') if p.is_file())
            pacote={'ok':True,'formato':'pasta','caminho':str(out),'arquivos':len(itens)+1,'bytes':bytes_out,'sha256':''}
        else:
            out=entrega/f"esquadrao-{w['id']}.zip"
            with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
                for p in itens: z.write(p,p.relative_to(root))
                z.writestr('LunderCode-Esquadrao-Report.json',relatorio_json)
            h=hashlib.sha256()
            with out.open('rb') as f:
                for chunk in iter(lambda:f.read(1024*1024),b''): h.update(chunk)
            pacote={'ok':True,'formato':'zip','caminho':str(out),'arquivo':str(out),'arquivos':len(itens)+1,'bytes':out.stat().st_size,'sha256':h.hexdigest()}
        w['pacote']=pacote
        return pacote
