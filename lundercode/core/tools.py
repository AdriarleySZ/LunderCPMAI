"""Ferramentas do agente com workspace confinado e comandos sem shell."""
import json
import os
import shutil
import signal
import subprocess
import time
import uuid
from pathlib import Path

from .. import seguranca


class ToolError(RuntimeError):
    pass


COMMANDS = {"python", "python3", "pytest", "node", "npm", "git", "gradle", "gradlew"}
GIT_SAFE = {"status", "diff", "log", "rev-parse", "ls-files", "branch"}

TOOLS = [
 {"type":"function","function":{"name":"list_files","description":"Lista arquivos do projeto, ignorando dependências e pastas geradas.","parameters":{"type":"object","properties":{"path":{"type":"string","description":"Subpasta relativa; use . para raiz"}},"required":["path"]}}},
 {"type":"function","function":{"name":"read_file","description":"Lê um arquivo de texto do workspace.","parameters":{"type":"object","properties":{"path":{"type":"string"}},"required":["path"]}}},
 {"type":"function","function":{"name":"write_file","description":"Cria ou substitui um arquivo de texto dentro do workspace. O sistema salva cópia de segurança antes de substituir.","parameters":{"type":"object","properties":{"path":{"type":"string"},"content":{"type":"string"}},"required":["path","content"]}}},
 {"type":"function","function":{"name":"search_text","description":"Pesquisa texto em arquivos do projeto.","parameters":{"type":"object","properties":{"query":{"type":"string"},"path":{"type":"string"}},"required":["query","path"]}}},
 {"type":"function","function":{"name":"run_command","description":"Executa um comando permitido como lista de argumentos, sem shell. Use apenas comandos de build/teste e inspeção.","parameters":{"type":"object","properties":{"argv":{"type":"array","items":{"type":"string"}},"timeout":{"type":"integer"}},"required":["argv"]}}}
]

IGNORE = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".gradle", ".lundercode"}
SENSITIVE_NAMES = {".env", ".npmrc", ".pypirc", "credentials.json", "secrets.json", "service-account.json"}

def sensitive(path):
    return any(part in SENSITIVE_NAMES or part.startswith(".env.") or part.startswith("id_rsa") or part.startswith("id_ed25519") for part in Path(path).parts) or Path(path).suffix.lower() in (".pem", ".key", ".pfx")

def backup_path(root: Path, session_id: str) -> Path:
    root=Path(root).resolve()
    candidate=(root/".lundercode"/"backups"/str(session_id)).resolve()
    try: candidate.relative_to(root)
    except ValueError: candidate=(root/".lundercode-backups"/str(session_id)).resolve()
    return candidate

class WorkspaceTools:
    def __init__(self, root: Path, timeout=90, cancel_event=None, backup_dir=None, secrets=(), approval_handler=None):
        self.root = Path(root).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.timeout = max(5, min(int(timeout), 300))
        self.cancel_event = cancel_event
        self.secrets = list(secrets or [])
        self.approval_handler = approval_handler
        if backup_dir:
            candidate=Path(backup_dir).resolve()
            try: candidate.relative_to(self.root)
            except ValueError: candidate=backup_path(self.root, Path(backup_dir).name)
            self.backups=candidate
        else:
            self.backups=backup_path(self.root,"default")

    def _path(self, raw):
        target = (self.root / str(raw or ".")).resolve()
        try:
            target.relative_to(self.root)
        except ValueError:
            raise ToolError("Acesso negado: caminho fora do workspace.")
        rel=target.relative_to(self.root)
        if any(part in IGNORE for part in rel.parts):
            raise ToolError("Acesso a diretórios internos, dependências e arquivos gerados é bloqueado.")
        return target

    @staticmethod
    def _matar(proc):
        try:
            if os.name != "nt": os.killpg(proc.pid, signal.SIGKILL)
            else: proc.kill()
        except (OSError, ProcessLookupError):
            try: proc.kill()
            except OSError: pass

    def call(self, name, args):
        if name == "list_files":
            base = self._path(args.get("path", "."))
            if not base.is_dir(): raise ToolError("Diretório não encontrado.")
            out=[]
            for p in sorted(base.rglob("*")):
                if any(part in IGNORE for part in p.relative_to(self.root).parts): continue
                if p.is_file() and not sensitive(p.relative_to(self.root)): out.append(str(p.relative_to(self.root)))
                if len(out)>=300: break
            return {"files":out}
        if name == "read_file":
            p=self._path(args.get("path"))
            if sensitive(p.relative_to(self.root)): raise ToolError("Leitura de arquivos de credenciais e segredos é bloqueada.")
            if not p.is_file(): raise ToolError("Arquivo não encontrado.")
            if p.stat().st_size > 1_000_000: raise ToolError("Arquivo excede 1 MB; leia partes menores.")
            try: return {"path":str(p.relative_to(self.root)),"content":seguranca.redigir(p.read_text(encoding="utf-8"),self.secrets)}
            except UnicodeError: raise ToolError("Arquivo não é texto UTF-8.")
        if name == "write_file":
            p=self._path(args.get("path")); content=args.get("content")
            if sensitive(p.relative_to(self.root)): raise ToolError("Alteração de arquivos de credenciais e segredos é bloqueada.")
            if not isinstance(content,str): raise ToolError("content precisa ser texto.")
            if len(content.encode("utf-8")) > 1_000_000: raise ToolError("Arquivo excede 1 MB.")
            p.parent.mkdir(parents=True,exist_ok=True)
            existed_before=p.exists()
            if existed_before:
                rel=p.relative_to(self.root)
                backup=self.backups / rel
                try: backup.resolve().relative_to(self.backups.resolve())
                except ValueError: raise ToolError("Caminho de backup inválido.")
                if not backup.exists():
                    backup.parent.mkdir(parents=True,exist_ok=True)
                    backup.write_bytes(p.read_bytes())
            temp=p.with_name(p.name+".lundercode-"+uuid.uuid4().hex+".tmp")
            try:
                with temp.open("x",encoding="utf-8") as f: f.write(content)
                os.replace(temp,p)
            finally:
                try: temp.unlink(missing_ok=True)
                except OSError: pass
            return {"ok":True,"path":str(p.relative_to(self.root)),"bytes":p.stat().st_size,"backup":bool(existed_before)}
        if name == "search_text":
            q=str(args.get("query", "")); base=self._path(args.get("path", "."))
            if not q: raise ToolError("Consulta vazia.")
            hits=[]
            for p in base.rglob("*"):
                if not p.is_file() or sensitive(p.relative_to(self.root)) or any(x in IGNORE for x in p.relative_to(self.root).parts): continue
                try:
                    if p.stat().st_size>300_000: continue
                    for n,line in enumerate(p.read_text(encoding="utf-8").splitlines(),1):
                        if q.casefold() in line.casefold(): hits.append({"path":str(p.relative_to(self.root)),"line":n,"text":seguranca.redigir(line[:300],self.secrets)})
                        if len(hits)>=100: return {"matches":hits}
                except (OSError,UnicodeError): pass
            return {"matches":hits}
        if name == "run_command":
            argv=args.get("argv")
            if not isinstance(argv,list) or not argv or not all(isinstance(x,str) for x in argv): raise ToolError("argv inválido.")
            exe=Path(argv[0]).name.lower()
            if exe not in COMMANDS: raise ToolError("Comando não permitido: "+exe)
            pedido_aprovacao=""
            if exe == "npm" and len(argv)>1 and argv[1]=="install":
                if any(x in ("-g","--global","--force","--unsafe-perm","--prefix","--location","--workspace","--workspaces") or x.startswith("--prefix=") for x in argv[2:]):
                    raise ToolError("Instalação global/forçada não é permitida pelo agente.")
                pedido_aprovacao="npm install" + (" " + " ".join(argv[2:]) if len(argv)>2 else "")
            if exe in {"python","python3"} and len(argv)>3 and argv[1:3]==["-m","pip"] and argv[3]=="install":
                if len(argv[0].split("/"))<2 or ".venv" not in Path(argv[0]).parts:
                    raise ToolError("Instalação Python só é permitida em um interpretador dentro de .venv.")
                if any(x in ("--user","--break-system-packages","--prefix","--root","--target") or x.startswith(("--prefix=","--root=","--target=")) for x in argv[4:]):
                    raise ToolError("Instalação global de pacotes não é permitida.")
                pedido_aprovacao="instalação Python em .venv: " + " ".join(argv[4:])
            if pedido_aprovacao:
                if not self.approval_handler or not self.approval_handler(pedido_aprovacao):
                    raise ToolError("A instalação foi recusada ou expirou; peça autorização ao usuário antes de tentar novamente.")
            candidato=Path(argv[0])
            if candidato.is_absolute() or len(candidato.parts)>1:
                resolved=candidato.expanduser().resolve()
                try: resolved.relative_to(self.root)
                except ValueError: raise ToolError("Executáveis personalizados fora do workspace não são permitidos.")
                if not resolved.is_file(): raise ToolError("Executável não encontrado no workspace.")
                argv=list(argv); argv[0]=str(resolved)
            else:
                resolved=shutil.which(exe)
                if not resolved: raise ToolError("Executável não encontrado no PATH: "+exe)
                argv=list(argv); argv[0]=resolved
            if any(x in ("-c","-e","--eval","--exec","-i","--require","--import") for x in argv[1:]): raise ToolError("Execução inline ou carregamento arbitrário não permitido.")
            if exe == "git" and (len(argv) < 2 or argv[1] not in GIT_SAFE):
                raise ToolError("Git limitado a status, diff, log, show, rev-parse, ls-files e branch.")
            if exe == "git" and argv[1] == "branch" and any(x in argv[2:] for x in ("-d", "-D", "--delete", "-m", "-M", "-c", "-C")):
                raise ToolError("Alterações e exclusões de branches não são permitidas.")
            if exe == "npm" and len(argv) > 1 and argv[1] not in {"test", "run", "list", "ls", "view", "--version", "install"}:
                raise ToolError("Comando npm não permitido pelo executor.")
            if exe == "npm" and any(x in ("--prefix","--global","-g","--workspace","--workspaces") or x.startswith("--prefix=") for x in argv[2:]):
                raise ToolError("npm não pode operar fora do workspace nem instalar globalmente.")
            if exe == "npm" and len(argv) > 2 and argv[1] == "run" and argv[2] not in {"test", "build", "lint", "check", "typecheck", "test:unit", "test:e2e", "format:check"}:
                raise ToolError("npm run limitado a scripts comuns de teste, build e lint.")
            if exe in {"python", "python3"}:
                if len(argv)>2 and argv[1]=="-m" and argv[2] not in {"unittest","pytest","compileall","doctest","pip"}:
                    raise ToolError("Python -m limitado a unittest, pytest, compileall e pip em .venv com aprovação.")
                if len(argv)>1 and argv[1] not in {"-m","--version","-V"} and not argv[1].startswith("-"):
                    script=(self.root/argv[1]).resolve()
                    try: script.relative_to(self.root)
                    except ValueError: raise ToolError("Scripts Python fora do workspace são bloqueados.")
                    if not script.is_file() or script.suffix.lower()!=".py": raise ToolError("Execute apenas arquivos .py existentes no workspace.")
                if len(argv)>2 and argv[1]=="-m" and argv[2]=="pip" and (len(argv)<4 or argv[3] not in {"install","list","show","check"}):
                    raise ToolError("pip limitado a install aprovado, list, show e check.")
                if len(argv)>2 and argv[1]=="-m" and argv[2] in {"ensurepip","venv"}:
                    raise ToolError("Criação de ambientes e bootstrap de pip são bloqueados pelo agente.")
            if exe == "node":
                if len(argv)!=3 or argv[1]!="--check": raise ToolError("Node é limitado à verificação sintática `node --check arquivo.js`.")
                script=(self.root/argv[2]).resolve()
                try: script.relative_to(self.root)
                except ValueError: raise ToolError("Scripts Node fora do workspace são bloqueados.")
            if exe in {"gradle","gradlew"}:
                tarefas=[x for x in argv[1:] if not x.startswith("-")]
                if not tarefas and "--version" in argv[1:]: tarefas=["--version"]
                if not tarefas or any(x not in {"test","check","build","assembleDebug","lint","tasks","--version"} for x in tarefas):
                    raise ToolError("Gradle limitado a test, check, build, assembleDebug, lint e tasks.")
                if any(x in ("-I","--init-script","-p","--project-dir","--include-build") or x.startswith("--init-script=") for x in argv[1:]):
                    raise ToolError("Scripts e projetos externos do Gradle são bloqueados.")
            if exe == "git" and any(x in ("--output","--work-tree","--git-dir","--exec-path","-c","--config-env") for x in argv[2:]):
                raise ToolError("Opções de escrita e configuração externa do Git são bloqueadas.")
            if exe in {"gradle", "gradlew"} and any(x in {"publish", "uploadArchives", "signing"} for x in argv[1:]):
                raise ToolError("Publicação de artefatos não é permitida pelo executor automático.")
            timeout=max(5,min(int(args.get("timeout",self.timeout)),self.timeout))
            env={k:v for k,v in os.environ.items() if not any(s in k.upper() for s in ("TOKEN","SECRET","PASSWORD","API_KEY","AUTH"))}
            env["GIT_TERMINAL_PROMPT"]="0"
            try:
                proc=subprocess.Popen(argv,cwd=self.root,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,
                    encoding="utf-8",errors="replace",env=env,shell=False,
                    start_new_session=(os.name != "nt"))
                inicio=time.monotonic()
                while proc.poll() is None:
                    if self.cancel_event is not None and self.cancel_event.is_set():
                        self._matar(proc); proc.communicate(timeout=3)
                        raise ToolError("Comando interrompido pelo usuário.")
                    if time.monotonic()-inicio > timeout:
                        self._matar(proc); proc.communicate(timeout=3)
                        raise ToolError(f"Comando excedeu {timeout} segundos.")
                    time.sleep(0.15)
                stdout,stderr=proc.communicate()
                return {"returncode":proc.returncode,"stdout":seguranca.redigir(stdout[-12000:],self.secrets),"stderr":seguranca.redigir(stderr[-12000:],self.secrets)}
            except (OSError, ValueError) as exc:
                raise ToolError(f"Não foi possível iniciar o comando: {exc}") from exc
        raise ToolError(f"Ferramenta desconhecida: {str(name)[:60]}. Use uma destas: " + ", ".join(t["function"]["name"] for t in TOOLS) + ".")
