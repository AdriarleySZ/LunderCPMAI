"""Esquadrão de terminais reais do OpenCode.

Cada tarefa ganha uma sessão de terminal (PTY) própria, rodando `opencode run` no workspace
autorizado. A LunderCode acompanha o texto do terminal, espera um marcador de fim e, quando todos
terminam, abre uma sessão de integração e roda a verificação final de verdade.

Não existe "OpenCode Desktop que compila": o aplicativo Desktop é outro cliente do OpenCode, sem
uma API documentada para receber o resultado destes terminais. O que faz o papel de "compilar tudo"
aqui é a verificação final da LunderCode (comando detectado ou informado), com código de saída real.
"""

import filecmp
import fnmatch
import hashlib
import json
import os
import re
import shutil
import subprocess
import threading
import time
import uuid
import zipfile
from pathlib import Path

from . import seguranca
from .opencode import pasta_de_trabalho

MAX_TAREFAS = 6
MAX_TENTATIVAS = 3
MAX_TERMINAIS = 9
SENTINELA_PREFIXO = "__LUNDERCODE_FIM_"
_RX_ANSI = re.compile(r"\x1b(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])")
_RX_MODELO = re.compile(r"^[\w.:/@#+-]{1,120}$")
ESTADOS_ATIVOS = ("preparando", "executando", "integrando", "verificando")
PACOTE_MAX_BYTES = 500 * 1024 * 1024
PACOTE_MAX_ARQUIVOS = 20000
PACOTE_IGNORAR_DIRS = {
    ".git", ".hg", ".svn", ".lundercode", "_entrega", "node_modules", "venv", ".venv",
    "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
}
PACOTE_IGNORAR_ARQUIVOS = (
    ".env", ".env.*", "*.pem", "*.key", "*.pfx", "id_rsa*", "id_ed25519*",
    ".npmrc", ".pypirc", "credentials.json", "service-account*.json",
)


def _ps(texto) -> str:
    """Literal de string do PowerShell (aspas simples, dobrando as internas)."""
    return "'" + str(texto).replace("'", "''") + "'"


def _limpar(texto: str, segredos=()) -> str:
    return seguranca.redigir(_RX_ANSI.sub("", str(texto)), segredos)


class Tarefa:
    def __init__(self, indice: int, texto: str, prompt: Path, log: Path,
                 pasta: Path | None = None, grupo: int = 0, tentativa: int = 1):
        self.id = f"t{indice}"
        self.titulo = (f"Trabalhador {indice}" if tentativa <= 1
                       else f"Trabalhador {indice} · tentativa {tentativa}")
        self.texto = texto
        self.prompt = prompt
        self.log_path = log
        self.pasta = Path(pasta) if pasta else None
        self.grupo = int(grupo or indice)
        self.tentativa = int(tentativa or 1)
        self.vencedor = False
        self.terminal_id = ""
        self.estado = "aguardando"
        self.codigo: int | None = None
        self.inicio = 0.0
        self.fim = 0.0
        self.log = ""
        self.erro = ""
        self._fim = threading.Event()

    def resumo_json(self) -> dict:
        return {
            "id": self.id, "titulo": self.titulo, "texto": self.texto,
            "terminal_id": self.terminal_id, "estado": self.estado,
            "codigo": self.codigo, "inicio": self.inicio, "fim": self.fim,
            "duracao_s": round((self.fim or time.time()) - self.inicio, 1) if self.inicio else 0,
            "log": self.log[-12000:], "erro": self.erro,
            "grupo": self.grupo, "tentativa": self.tentativa,
            "vencedor": self.vencedor, "pasta": str(self.pasta or ""),
        }


class Trabalho:
    def __init__(self, objetivo: str, pasta: Path, tarefas: list[Tarefa], comando_final: str,
                 tentativas: int = 1):
        self.id = uuid.uuid4().hex[:10]
        # O marcador completo não aparece no comando digitado (o PowerShell ecoa o comando);
        # ele é montado em pedaços na saída, então só a execução real o produz.
        self.sentinela = SENTINELA_PREFIXO + uuid.uuid4().hex[:12] + "__"
        self.objetivo = objetivo
        self.pasta = pasta
        self.tarefas = tarefas
        self.tentativas = int(tentativas or 1)
        self.comando_final = comando_final
        self.estado = "preparando"
        self.criado = time.time()
        self.inicio = self.criado
        self.fim = 0.0
        self.erro = ""
        self.teste: dict | None = None
        self.integrador: dict | None = None
        self.pacote: dict | None = None
        self.cancelar = threading.Event()
        self.thread: threading.Thread | None = None
        self.base = pasta / ".lundercode" / "esquadrao" / self.id

    def resumo_json(self) -> dict:
        return {
            "id": self.id, "objetivo": self.objetivo, "pasta": str(self.pasta),
            "estado": self.estado, "criado": self.criado, "inicio": self.inicio,
            "fim": self.fim, "duracao_s": round((self.fim or time.time()) - self.criado, 1),
            "tarefas": [t.resumo_json() for t in self.tarefas],
            "concluidas": sum(1 for t in self.tarefas if t.estado == "concluido"),
            "total": len(self.tarefas), "tentativas": self.tentativas,
            "grupos": len({t.grupo for t in self.tarefas}) or len(self.tarefas),
            "teste": self.teste, "integrador": self.integrador,
            "pacote": self.pacote,
            "comando_final": self.comando_final, "erro": self.erro,
            "pasta_registros": str(self.base),
        }


class Esquadrao:
    def __init__(self, cfg, terminais, laboratorio, registro=None):
        self.cfg = cfg
        self.terminais = terminais
        self.lab = laboratorio
        self.registro = registro
        self.trabalho: Trabalho | None = None
        self.historico: list[Trabalho] = []
        self._trava_pacote = threading.Lock()

    # ---------- diagnóstico ----------

    def _opencode(self) -> str | None:
        # O instalador do Windows pode deixar o npm fora do PATH desta sessão; o terminal já
        # resolve isso, então usamos a mesma preparação antes de procurar o CLI.
        try:
            from .terminal import _garantir_path
            _garantir_path()
        except Exception:
            pass
        return shutil.which("opencode") or shutil.which("opencode.cmd") or shutil.which("opencode.exe")

    @staticmethod
    def _desktop() -> str | None:
        """Caminho do OpenCode Desktop, quando instalado. Ele é um cliente, não um compilador."""
        if os.name != "nt":
            return None
        base = Path(os.environ.get("LOCALAPPDATA", "") or "")
        candidatos = [
            base / "Programs" / "@opencodedesktop" / "OpenCode.exe",
            base / "Programs" / "OpenCode" / "OpenCode.exe",
            base / "Programs" / "opencode-desktop" / "OpenCode.exe",
        ]
        for c in candidatos:
            if c.is_file():
                return str(c)
        return None

    def disponivel(self) -> dict:
        exe = self._opencode()
        desktop = self._desktop()
        try:
            from .terminal import diagnostico
            terminal_ok = bool(diagnostico().get("terminal_completo", True))
        except Exception:
            terminal_ok = True
        return {"ok": bool(exe), "caminho": exe or "", "desktop": desktop or "",
                "terminal_ok": terminal_ok,
                "terminal_erro": "" if terminal_ok else
                "o terminal completo do Windows precisa do pywinpty (instale com `pip install pywinpty`)",
                "erro": "" if exe else "OpenCode não encontrado no PATH. Instale com `npm i -g @opencode/cli`.",
                "max_tarefas": MAX_TAREFAS, "max_tentativas": MAX_TENTATIVAS,
                "max_terminais": MAX_TERMINAIS}

    def abrir_desktop(self, pasta: Path | None = None) -> dict:
        """Abre o aplicativo Desktop na pasta do trabalho. Não envia código nem compila por conta própria."""
        exe = self._desktop()
        if not exe:
            raise ValueError("OpenCode Desktop não está instalado neste computador")
        alvo = Path(pasta).resolve() if pasta else (self.trabalho.pasta if self.trabalho else pasta_de_trabalho(self.cfg))
        if not alvo.is_dir():
            raise ValueError("a pasta do workspace não existe")
        try:
            subprocess.Popen([exe, str(alvo)], cwd=str(alvo), close_fds=True)
        except OSError as e:
            raise ValueError(f"não consegui abrir o OpenCode Desktop: {e}") from e
        self._log(f"OpenCode Desktop aberto em {alvo}")
        return {"ok": True, "caminho": exe, "pasta": str(alvo),
                "aviso": "o Desktop é um cliente; a verificação/compilação real é feita pela LunderCode"}

    def _segredos(self) -> list[str]:
        return [str(self.cfg.get("opencode_senha", "") or "")]

    def _log(self, texto: str) -> None:
        if self.registro:
            try:
                self.registro.registrar("esquadrao", texto)
            except Exception:
                pass
        try:
            self.lab._log("esquadrao", texto)
        except Exception:
            pass

    # ---------- início ----------

    def iniciar(self, objetivo: str, tarefas: list[str] | list[dict], pasta: Path | None = None,
                modelo: str = "", comando_final: str = "", tentativas: int = 1) -> dict:
        if self.trabalho and self.trabalho.estado in ESTADOS_ATIVOS:
            raise ValueError("já existe um esquadrão rodando; espere terminar ou pare o atual")
        # Um trabalho antigo já terminou: fecha os PTYs dele antes de abrir outros.
        if self.trabalho is not None:
            self._fechar_terminais(self.trabalho)
        objetivo = str(objetivo or "").strip()
        if len(objetivo) < 8:
            raise ValueError("descreva o objetivo com pelo menos 8 caracteres")
        if len(objetivo) > 8000:
            raise ValueError("objetivo grande demais (máximo 8000 caracteres)")
        exe = self._opencode()
        if not exe:
            raise ValueError("OpenCode não encontrado no PATH. Instale com `npm i -g @opencode/cli`.")
        disp = self.disponivel()
        if not disp.get("terminal_ok", True):
            raise ValueError(disp.get("terminal_erro") or "o terminal completo não está disponível")
        pasta = Path(pasta).resolve() if pasta else pasta_de_trabalho(self.cfg)
        if not pasta.is_dir():
            raise ValueError("a pasta do workspace não existe")

        textos: list[str] = []
        for item in tarefas or []:
            texto = str(item.get("texto") if isinstance(item, dict) else item or "").strip()
            if texto:
                textos.append(texto[:4000])
        if not textos:
            raise ValueError("escreva pelo menos uma tarefa, uma por linha")
        if len(textos) > MAX_TAREFAS:
            raise ValueError(f"no máximo {MAX_TAREFAS} tarefas simultâneas")
        try:
            tentativas = int(tentativas or 1)
        except (TypeError, ValueError):
            tentativas = 1
        tentativas = max(1, min(MAX_TENTATIVAS, tentativas))
        if len(textos) * tentativas > MAX_TERMINAIS:
            raise ValueError(
                f"com {tentativas} tentativa(s), use no máximo {MAX_TERMINAIS // tentativas} tarefa(s)")

        modelo = str(modelo or self.cfg.get("opencode_modelo", "") or "").strip()
        if modelo and not _RX_MODELO.match(modelo):
            raise ValueError("nome de modelo inválido (use provedor/modelo)")
        comando_final = str(comando_final or self.cfg.get("lab_comando_testes", "") or "").strip()[:500]

        base = pasta / ".lundercode" / "esquadrao" / (
            time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6])
        base.mkdir(parents=True, exist_ok=True)
        tarefas_obj: list[Tarefa] = []
        indice = 0
        for i, texto in enumerate(textos, 1):
            for tentativa in range(1, tentativas + 1):
                indice += 1
                pasta_tarefa = pasta
                if tentativas > 1:
                    pasta_tarefa = base / "copias" / f"t{i}" / f"a{tentativa}"
                    try:
                        self._copiar_workspace(pasta, pasta_tarefa)
                    except OSError as e:
                        raise ValueError(f"não consegui criar a cópia isolada da tentativa {tentativa}: {e}") from e
                prompt = base / f"tarefa-{i}-{tentativa}.txt"
                prompt.write_text(
                    self._prompt_trabalhador(indice, texto, objetivo, pasta_tarefa, tentativa, tentativas),
                    encoding="utf-8")
                tarefas_obj.append(Tarefa(
                    indice, texto, prompt, base / f"terminal-{indice}.log",
                    pasta=pasta_tarefa, grupo=i, tentativa=tentativa))

        t = Trabalho(objetivo, pasta, tarefas_obj, comando_final, tentativas=tentativas)
        # O diretório real carrega o id do trabalho, para os logs não se misturarem.
        t.base = base
        self.trabalho = t
        self.historico.insert(0, t)
        del self.historico[8:]
        t.thread = threading.Thread(target=self._rodar, args=(t, exe, modelo), daemon=True, name=f"esquadrao-{t.id}")
        t.thread.start()
        self._log(f"{t.id} iniciado com {len(tarefas_obj)} terminal(is) em {pasta}")
        return t.resumo_json()

    def _copiar_workspace(self, origem: Path, destino: Path) -> None:
        """Copia o projeto para uma tentativa isolada, sem caches nem credenciais internas."""
        if destino.exists():
            shutil.rmtree(destino, ignore_errors=True)
        destino.parent.mkdir(parents=True, exist_ok=True)

        def ignorar(_pasta, nomes):
            return [n for n in nomes if n in PACOTE_IGNORAR_DIRS or n.startswith(".lundercode")]

        shutil.copytree(origem, destino, ignore=ignorar, symlinks=False,
                        ignore_dangling_symlinks=True)

    def _aplicar_diferencas(self, base: Path, copia: Path) -> int:
        """Aplica de volta só arquivos novos/alterados da tentativa vencedora."""
        mudados = 0
        for raiz, dirs, nomes in os.walk(copia, followlinks=False):
            raiz_p = Path(raiz)
            dirs[:] = [d for d in dirs if d not in PACOTE_IGNORAR_DIRS and not (raiz_p / d).is_symlink()]
            for nome in nomes:
                origem = raiz_p / nome
                if origem.is_symlink() or not origem.is_file():
                    continue
                try:
                    rel = origem.relative_to(copia)
                except ValueError:
                    continue
                if any(parte in PACOTE_IGNORAR_DIRS or parte.startswith(".lundercode")
                       for parte in rel.parts):
                    continue
                alvo = base / rel
                if alvo.is_file() and filecmp.cmp(alvo, origem, shallow=False):
                    continue
                alvo.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(origem, alvo)
                mudados += 1
        return mudados

    def _aplicar_vencedores(self, t: Trabalho) -> list[int]:
        """Escolhe uma tentativa vencedora por tarefa e aplica as mudanças no workspace."""
        if t.tentativas <= 1 or t.cancelar.is_set():
            for tarefa in t.tarefas:
                tarefa.vencedor = tarefa.estado == "concluido"
            return []
        grupos: dict[int, list[Tarefa]] = {}
        for tarefa in t.tarefas:
            grupos.setdefault(tarefa.grupo, []).append(tarefa)
        sem_vencedor: list[int] = []
        for grupo, lista in sorted(grupos.items()):
            bons = [x for x in lista if x.estado == "concluido" and x.pasta]
            if not bons:
                sem_vencedor.append(grupo)
                self._log(f"{t.id}: tarefa {grupo} sem tentativa concluída")
                continue
            bons.sort(key=lambda x: (round((x.fim or time.time()) - x.inicio, 3), x.tentativa))
            vencedor = bons[0]
            vencedor.vencedor = True
            try:
                mudados = self._aplicar_diferencas(t.pasta, vencedor.pasta)
                self._log(f"{t.id}: tarefa {grupo} usou a tentativa {vencedor.tentativa} "
                          f"({mudados} arquivo(s) aplicado(s))")
            except OSError as e:
                sem_vencedor.append(grupo)
                self._log(f"{t.id}: falha ao aplicar a tentativa {vencedor.tentativa}: {e}")
        return sem_vencedor

    def _prompt_trabalhador(self, indice: int, texto: str, objetivo: str, pasta: Path,
                            tentativa: int = 1, total_tentativas: int = 1) -> str:
        extra = ""
        if total_tentativas > 1:
            extra = ("\n- Esta é uma tentativa independente entre "
                     f"{total_tentativas}; implemente a tarefa inteira sem depender das outras.\n"
                     "- Você está em uma cópia isolada do projeto. Só a tentativa escolhida será aplicada.")
        return "\n".join([
            f"Você é o TRABALHADOR {indice} de um esquadrão de programação.",
            f"Workspace autorizado (única árvore que você pode ler ou alterar): {pasta}",
            f"Objetivo geral do usuário: {objetivo}",
            "",
            "Sua tarefa específica:",
            texto,
            "",
            "Regras:",
            "- Trabalhe só no que a sua tarefa pede; não refaça o trabalho dos outros trabalhadores.",
            "- Não leia nem escreva fora do workspace; não procure credenciais nem arquivos pessoais.",
            "- Não rode comandos destrutivos, instalações ou downloads.",
            "- Prefira mudanças pequenas e testes de regressão.",
            "- Ao terminar, responda em português com: o que mudou, arquivos tocados e como verificou.",
            "- Se não conseguir concluir, diga exatamente o que faltou; não invente sucesso."
            + extra,
        ])

    def _comando(self, exe: str, modelo: str, titulo: str, prompt: Path, sentinela: str) -> str:
        cmd = "& " + _ps(exe) + " run"
        if modelo:
            cmd += " --model " + _ps(modelo)
        cmd += " --title " + _ps(titulo[:80])
        # O prompt vai como anexo: uma mensagem de várias linhas na linha de comando do Windows
        # chega truncada ao processo. O anexo preserva o texto inteiro e o encoding.
        cmd += " --file " + _ps(prompt)
        cmd += " 'Siga exatamente as instrucoes do arquivo anexado. Responda em portugues do Brasil.'"
        sufixo = sentinela[len(SENTINELA_PREFIXO):-2]
        # Constrói o marcador na saída em duas partes para não casar com o eco do comando.
        return cmd + "; Write-Output ('" + SENTINELA_PREFIXO + "' + '" + sufixo + "__ ' + $LASTEXITCODE)"

    # ---------- execução ----------

    def _rodar(self, t: Trabalho, exe: str, modelo: str) -> None:
        try:
            t.estado = "executando"
            threads = []
            for tarefa in t.tarefas:
                if t.cancelar.is_set():
                    break
                s = self.terminais.criar(tipo="custom", comando=self._comando(
                    exe, modelo, f"OpenCode - {tarefa.titulo}", tarefa.prompt, t.sentinela),
                    cwd=str(tarefa.pasta or t.pasta), cols=150, rows=42)
                s.titulo = f"OpenCode - {tarefa.titulo}"
                tarefa.terminal_id = s.id
                tarefa.estado = "executando"
                tarefa.inicio = time.time()
                th = threading.Thread(target=self._acompanhar, args=(t, tarefa, s), daemon=True,
                                      name=f"esquadrao-{t.id}-{tarefa.id}")
                th.start()
                threads.append(th)
            for th in threads:
                while th.is_alive() and not t.cancelar.is_set():
                    th.join(timeout=0.3)
            if t.cancelar.is_set():
                t.estado = "cancelado"
                return
            sem_vencedor = self._aplicar_vencedores(t)
            falhas = [x.titulo for x in t.tarefas if x.estado != "concluido"]
            if sem_vencedor:
                t.erro = "tarefa(s) sem tentativa concluída: " + ", ".join(
                    f"tarefa {g}" for g in sem_vencedor)
                self._log(f"{t.id}: {t.erro}; abrindo integração mesmo assim")
            elif t.tentativas <= 1 and falhas:
                # A integração ainda roda para explicar o que falhou, mas o resultado não é sucesso.
                t.erro = "trabalhador(es) sem sucesso: " + ", ".join(falhas)
                self._log(f"{t.id}: {t.erro}; abrindo integração mesmo assim")
            self._integrar(t, exe, modelo)
        except Exception as e:
            self._fechar_terminais(t)
            t.erro = seguranca.redigir(f"erro interno no esquadrão: {e}", self._segredos())
            t.estado = "falhou"
            self._log(f"{t.id}: {t.erro}")
        finally:
            t.fim = time.time()
            if t.estado in ESTADOS_ATIVOS:
                t.estado = "falhou"
            self._log(f"{t.id} terminou: {t.estado}")

    def _acompanhar(self, t: Trabalho, tarefa: Tarefa, sessao) -> None:
        timeout = max(30.0, float(self.cfg.get("lab_timeout_s", 900) or 900))
        limite = time.time() + timeout
        rx_fim = re.compile(re.escape(t.sentinela) + r"\s+(-?\d+)")
        pos = 0
        try:
            while not t.cancelar.is_set() and time.time() < limite:
                dados, pos, vivo = sessao.ler(pos, timeout=1.0)
                if dados:
                    tarefa.log = _limpar((tarefa.log + dados.decode("utf-8", "replace")), self._segredos())[-200000:]
                    try:
                        tarefa.log_path.write_text(tarefa.log, encoding="utf-8")
                    except OSError:
                        pass
                    if t.integrador is not None and tarefa.id == "integrador":
                        t.integrador["log"] = tarefa.log[-12000:]
                        t.integrador["estado"] = tarefa.estado
                    achado = rx_fim.search(tarefa.log)
                    if achado:
                        tarefa.codigo = int(achado.group(1))
                        tarefa.estado = "concluido" if tarefa.codigo == 0 else "falhou"
                        if tarefa.codigo != 0:
                            tarefa.erro = f"o OpenCode terminou com código {tarefa.codigo}"
                        return
                if not vivo and not dados:
                    break
            if t.cancelar.is_set():
                tarefa.estado = "cancelado"
                tarefa.erro = "cancelado pelo usuário"
            elif time.time() >= limite:
                tarefa.estado = "falhou"
                tarefa.erro = f"tempo máximo de {int(timeout)} s esgotado"
                try:
                    sessao.fechar()
                except Exception:
                    pass
            else:
                tarefa.estado = "falhou"
                tarefa.erro = "o terminal encerrou antes de informar o código de saída"
        finally:
            tarefa.fim = time.time()
            tarefa._fim.set()
            self._log(f"{t.id}/{tarefa.id}: {tarefa.estado}"
                      + (f" (código {tarefa.codigo})" if tarefa.codigo is not None else ""))

    def _integrar(self, t: Trabalho, exe: str, modelo: str) -> None:
        if t.cancelar.is_set():
            t.estado = "cancelado"
            return
        t.estado = "integrando"
        resumos = []
        for tarefa in t.tarefas:
            marca = "VENCEDORA" if tarefa.vencedor else tarefa.estado
            resumos.append(f"## {tarefa.titulo} — {marca}\n"
                           f"Tarefa: {tarefa.texto}\nSaída (final):\n{tarefa.log[-6000:]}")
        prompt = t.base / "integracao.txt"
        prompt.write_text("\n\n".join([
            "Você é o INTEGRADOR do esquadrão. Os trabalhadores abaixo mexeram no mesmo workspace.",
            f"Workspace autorizado: {t.pasta}",
            f"Objetivo geral: {t.objetivo}",
            "",
            ("Quando houve mais de uma tentativa por tarefa, só a vencedora foi aplicada ao workspace. "
             "As demais são histórico; não tente aplicá-las."
             if t.tentativas > 1 else ""),
            "Verifique o estado real do workspace, encontre conflitos ou trabalho incompleto, corrija o que for",
            "necessário e explique o que ficou pendente. Não invente testes nem resultados. Não rode comandos",
            "destrutivos, instalações ou downloads. Responda em português do Brasil.",
            "",
            *resumos,
        ]), encoding="utf-8")
        log_path = t.base / "integracao.log"
        try:
            s = self.terminais.criar(tipo="custom", comando=self._comando(
                exe, modelo, "OpenCode - Integrador", prompt, t.sentinela),
                cwd=str(t.pasta), cols=150, rows=42)
            s.titulo = "OpenCode - Integrador"
        except Exception as e:
            t.integrador = {"estado": "falhou", "erro": f"não consegui abrir o integrador: {e}", "log": ""}
            t.erro = t.integrador["erro"]
            t.estado = "falhou"
            return
        fake = Tarefa(0, "integração", prompt, log_path)
        fake.id = "integrador"
        fake.titulo = "Integrador"
        fake.terminal_id = s.id
        fake.estado = "executando"
        fake.inicio = time.time()
        t.integrador = {"terminal_id": s.id, "estado": "executando", "log": "", "erro": ""}
        self._acompanhar(t, fake, s)
        t.integrador = fake.resumo_json()
        t.integrador["terminal_id"] = s.id
        if t.cancelar.is_set():
            t.estado = "cancelado"
            return
        if fake.estado != "concluido":
            t.erro = "a integração não terminou com sucesso: " + (fake.erro or "sem detalhe")
        self._verificar(t)

    def _verificar(self, t: Trabalho) -> None:
        t.estado = "verificando"
        try:
            resultado = self.lab.executar_testes(t.comando_final)
        except Exception as e:
            resultado = {"ok": False, "executado": False, "erro": f"falha ao executar a verificação: {e}"}
        t.teste = resultado
        if t.cancelar.is_set():
            t.estado = "cancelado"
        elif not resultado.get("executado"):
            t.estado = "revisar"
            t.erro = t.erro or "não consegui executar uma verificação final; defina o comando em Ajustes → Laboratório"
        elif resultado.get("ok"):
            # Testes passarem não apaga um trabalhador que falhou nem uma integração incompleta.
            t.estado = "revisar" if t.erro else "concluido"
        else:
            t.estado = "falhou"
            t.erro = t.erro or "a verificação final falhou; veja o log"

    # ---------- controle e estado ----------

    def _fechar_terminais(self, t: Trabalho) -> None:
        for tarefa in t.tarefas:
            if tarefa.terminal_id:
                try:
                    self.terminais.fechar(tarefa.terminal_id)
                except Exception:
                    pass
        if t.integrador and t.integrador.get("terminal_id"):
            try:
                self.terminais.fechar(t.integrador["terminal_id"])
            except Exception:
                pass

    def parar(self) -> bool:
        t = self.trabalho
        if not t or t.estado not in ESTADOS_ATIVOS:
            return False
        t.cancelar.set()
        t.estado = "cancelado"
        self._fechar_terminais(t)
        for tarefa in t.tarefas:
            if tarefa.estado in ("aguardando", "executando"):
                tarefa.estado = "cancelado"
        self._log(f"{t.id}: cancelado pelo usuário")
        return True

    def estado(self) -> dict:
        d = self.disponivel()
        t = self.trabalho
        d["trabalho"] = t.resumo_json() if t else None
        d["historico"] = [x.resumo_json() for x in self.historico[:6]]
        d["ativo"] = bool(t and t.estado in ESTADOS_ATIVOS)
        return d

    def fechar(self) -> None:
        t = self.trabalho
        if not t:
            return
        try:
            self.parar()
        except Exception:
            pass
        try:
            self._fechar_terminais(t)
        except Exception:
            pass

    def _sanitizar(self, texto, limite: int = 20000) -> str:
        return _limpar(str(texto or ""), self._segredos())[-int(limite):]

    def _texto_curto(self, texto, limite: int = 300) -> str:
        limpo = self._sanitizar(texto, 20000)
        return re.sub(r"\s+", " ", limpo).strip().replace("|", "\\|")[:int(limite)]

    def _listar_entrega(self, pasta: Path) -> tuple[list[tuple[Path, str, int]], int]:
        """Lista os arquivos que podem sair na entrega, com os mesmos limites do pacote."""
        itens: list[tuple[Path, str, int]] = []
        ignorados = 0
        total_bytes = 0
        for raiz, dirs, nomes in os.walk(pasta, followlinks=False):
            raiz_p = Path(raiz)
            dirs[:] = sorted(
                d for d in dirs
                if d not in PACOTE_IGNORAR_DIRS and not (raiz_p / d).is_symlink()
            )
            for nome_arquivo in sorted(nomes):
                caminho = raiz_p / nome_arquivo
                if caminho.is_symlink():
                    ignorados += 1
                    continue
                try:
                    rel = caminho.relative_to(pasta)
                except ValueError:
                    ignorados += 1
                    continue
                if any(parte in PACOTE_IGNORAR_DIRS for parte in rel.parts):
                    continue
                if any(fnmatch.fnmatch(nome_arquivo, padrao)
                       for padrao in PACOTE_IGNORAR_ARQUIVOS):
                    ignorados += 1
                    continue
                try:
                    info = caminho.stat()
                except OSError:
                    ignorados += 1
                    continue
                if not caminho.is_file():
                    ignorados += 1
                    continue
                total_bytes += info.st_size
                if total_bytes > PACOTE_MAX_BYTES:
                    raise ValueError(
                        f"o workspace passa de {PACOTE_MAX_BYTES // (1024 * 1024)} MB; "
                        "reduza-o antes de gerar a entrega")
                if len(itens) + 1 > PACOTE_MAX_ARQUIVOS:
                    raise ValueError(
                        f"o workspace tem mais de {PACOTE_MAX_ARQUIVOS} arquivos; "
                        "reduza-o antes de gerar a entrega")
                itens.append((caminho, rel.as_posix(), info.st_size))
        if not itens:
            raise ValueError("não há arquivos para entregar fora das pastas ignoradas")
        return itens, ignorados

    def _logs_entrega(self, t: Trabalho) -> dict[str, str]:
        logs: dict[str, str] = {}
        for tarefa in t.tarefas:
            if str(tarefa.log or "").strip():
                logs[f"{tarefa.id}.log"] = self._sanitizar(tarefa.log, 50000)
        if t.integrador and str(t.integrador.get("log") or "").strip():
            logs["integrador.log"] = self._sanitizar(t.integrador.get("log"), 50000)
        return logs

    def _relatorio_entrega(self, t: Trabalho, arquivos: list[tuple[Path, str, int]],
                           ignorados: int, logs: dict[str, str]) -> tuple[str, str]:
        teste = t.teste or {}
        executado = bool(teste.get("executado"))
        resultado = ("não executada" if not executado
                     else ("passou" if teste.get("ok") else "falhou"))
        comando = teste.get("comando") or t.comando_final or "não configurada"
        quando = time.strftime("%d/%m/%Y %H:%M:%S", time.localtime(t.criado))
        linhas = [
            "# Entrega do esquadrão LunderCode", "",
            f"- **Trabalho:** `{t.id}`",
            f"- **Projeto:** `{t.pasta.name or t.pasta}`",
            f"- **Objetivo:** {self._texto_curto(t.objetivo, 800)}",
            f"- **Estado:** {t.estado}",
            f"- **Criado em:** {quando}",
            f"- **Verificação final:** `{comando}` — **{resultado}**",
        ]
        if teste.get("codigo") is not None:
            linhas.append(f"- **Código de saída:** {teste.get('codigo')}")
        if teste.get("total") is not None:
            linhas.append(
                f"- **Testes:** {teste.get('total')} encontrados, "
                f"{teste.get('aprovados') if teste.get('aprovados') is not None else '—'} aprovados, "
                f"{teste.get('falhas', 0)} falha(s), {teste.get('ignorados', 0)} ignorado(s)")
        if t.erro:
            linhas.append(f"- **Aviso:** {self._texto_curto(t.erro, 800)}")
        if t.integrador:
            linhas.append(f"- **Integrador:** {t.integrador.get('estado') or 'sem estado'}")
            if t.integrador.get("erro"):
                linhas.append(f"- **Erro do integrador:** {self._texto_curto(t.integrador.get('erro'), 500)}")

        linhas += ["", "## Tarefas", "",
                   "| # | Tarefa | Estado | Vencedora | Duração |",
                   "|---|--------|--------|-----------|---------|"]
        for tarefa in t.tarefas:
            duracao = ("—" if not tarefa.inicio else
                       f"{max(0.0, (tarefa.fim or time.time()) - tarefa.inicio):.1f}s")
            vencedora = "sim" if tarefa.vencedor else "—"
            if tarefa.vencedor and t.tentativas > 1:
                vencedora = f"tentativa {tarefa.tentativa}"
            linhas.append(
                f"| {tarefa.grupo} | {self._texto_curto(tarefa.texto, 160)} | {tarefa.estado} | "
                f"{vencedora} | {duracao} |")

        linhas += ["", "## Conteúdo da entrega", "",
                   f"- **Arquivos do projeto:** {len(arquivos)}",
                   f"- **Itens ignorados:** {ignorados} (metadados, dependências, caches ou credenciais)",
                   "- **Relatório:** `_entrega/RELATORIO.md`",
                   "- **Relatório estruturado:** `_entrega/RELATORIO.json`"]
        if logs:
            linhas.append("- **Logs:** " + ", ".join(f"`_entrega/logs/{nome}`" for nome in sorted(logs)))
        else:
            linhas.append("- **Logs:** nenhum log disponível")

        if str(teste.get("log") or "").strip():
            linhas += ["", "## Saída da verificação final", "", "~~~text",
                       self._sanitizar(teste.get("log"), 4000), "~~~"]
        linhas += ["", "## Observações", "",
                   "- A entrega não inclui `.git`, `node_modules`, ambientes virtuais, a pasta "
                   "`.lundercode` nem arquivos comuns de credenciais.",
                   "- Os logs e os campos textuais foram limpos de códigos ANSI e de segredos "
                   "conhecidos; revise antes de compartilhar a entrega."]

        dados = {
            "gerado_em": time.time(), "gerado_em_texto": quando,
            "trabalho": t.id, "projeto": str(t.pasta.name or t.pasta),
            "objetivo": self._sanitizar(t.objetivo, 8000),
            "estado": t.estado, "erro": self._sanitizar(t.erro, 8000),
            "tentativas": t.tentativas,
            "tarefas": [{
                "id": x.id, "titulo": self._sanitizar(x.titulo, 8000),
                "texto": self._sanitizar(x.texto, 8000),
                "estado": x.estado, "codigo": x.codigo, "tentativa": x.tentativa,
                "vencedor": x.vencedor, "erro": self._sanitizar(x.erro, 8000),
                "duracao_s": round(max(0.0, (x.fim or time.time()) - x.inicio), 1) if x.inicio else 0,
            } for x in t.tarefas],
            "verificacao": {chave: (self._sanitizar(teste.get(chave), 8000)
                                   if isinstance(teste.get(chave), str) else teste.get(chave))
                            for chave in ("ok", "executado", "comando", "codigo", "total",
                                          "aprovados", "falhas", "ignorados", "duracao_s", "erro")},
            "integrador": {chave: (self._sanitizar((t.integrador or {}).get(chave), 8000)
                                   if isinstance((t.integrador or {}).get(chave), str)
                                   else (t.integrador or {}).get(chave))
                           for chave in ("estado", "erro", "codigo", "inicio", "fim", "duracao_s")},
            "entrega": {"arquivos": len(arquivos), "ignorados": ignorados,
                         "logs": sorted(logs)},
        }
        return "\n".join(linhas) + "\n", json.dumps(dados, ensure_ascii=False, indent=2)

    def _extras_entrega(self, t: Trabalho, relatorio_md: str,
                        relatorio_json: str, logs: dict[str, str]) -> dict[str, bytes]:
        extras = {"RELATORIO.md": relatorio_md.encode("utf-8"),
                  "RELATORIO.json": relatorio_json.encode("utf-8")}
        for nome, texto in logs.items():
            extras["logs/" + nome] = texto.encode("utf-8")
        return extras

    def empacotar(self, formato: str = "zip") -> dict:
        """Cria um zip ou uma pasta de entrega do workspace depois que o esquadrão terminou.

        A pasta de trabalho definida no Laboratório já é o destino real dos arquivos: os
        terminais escrevem nela (ou nas cópias isoladas e a LunderCode aplica a tentativa
        vencedora de volta). Esta função só consolida uma cópia portátil, com relatório e logs.
        O pacote não inclui metadados internos (.lundercode), repositórios, dependências
        reinstaláveis nem arquivos que costumam guardar credenciais.
        """
        formato = str(formato or "zip").strip().lower()
        if formato not in ("zip", "pasta"):
            raise ValueError("formato de entrega inválido; use 'zip' ou 'pasta'")
        t = self.trabalho
        if not t:
            raise ValueError("nenhum esquadrão para empacotar; rode o esquadrão primeiro")
        if t.estado in ESTADOS_ATIVOS:
            raise ValueError("espere o esquadrão terminar antes de gerar o pacote")
        if t.estado not in ("concluido", "revisar"):
            raise ValueError(f"não gero pacote de um trabalho com estado '{t.estado}'")
        with self._trava_pacote:
            pasta = Path(t.pasta).resolve()
            if not pasta.is_dir():
                raise ValueError("a pasta do workspace não existe mais")
            arquivos, ignorados = self._listar_entrega(pasta)
            logs = self._logs_entrega(t)
            relatorio_md, relatorio_json = self._relatorio_entrega(t, arquivos, ignorados, logs)
            extras = self._extras_entrega(t, relatorio_md, relatorio_json, logs)
            carimbo = time.strftime("%Y%m%d-%H%M%S")
            if formato == "zip":
                destino_dir = pasta / ".lundercode" / "pacotes"
                nome = f"{t.id}-{carimbo}-{uuid.uuid4().hex[:4]}.zip"
                destino = destino_dir / nome
            else:
                destino_dir = pasta / ".lundercode" / "entregas"
                nome = f"entrega-{t.id}-{carimbo}-{uuid.uuid4().hex[:4]}"
                destino = destino_dir / nome
            destino_dir.mkdir(parents=True, exist_ok=True)
            sha = ""
            try:
                if formato == "zip":
                    with zipfile.ZipFile(destino, "w", compression=zipfile.ZIP_DEFLATED,
                                         compresslevel=6) as z:
                        for caminho, rel, _tam in arquivos:
                            z.write(caminho, rel)
                        for extra_nome, bruto in extras.items():
                            z.writestr("_entrega/" + extra_nome, bruto)
                    resumo = hashlib.sha256()
                    with destino.open("rb") as f:
                        for pedaco in iter(lambda: f.read(1024 * 1024), b""):
                            resumo.update(pedaco)
                    sha = resumo.hexdigest()
                    bytes_ = destino.stat().st_size
                    relatorio = "_entrega/RELATORIO.md"
                else:
                    destino.mkdir(parents=True, exist_ok=False)
                    for caminho, rel, _tam in arquivos:
                        alvo = destino / rel
                        alvo.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(caminho, alvo)
                    for extra_nome, bruto in extras.items():
                        alvo = destino / "_entrega" / extra_nome
                        alvo.parent.mkdir(parents=True, exist_ok=True)
                        alvo.write_bytes(bruto)
                    bytes_ = sum(f.stat().st_size for f in destino.rglob("*") if f.is_file())
                    relatorio = str(destino / "_entrega" / "RELATORIO.md")
                pacote = {
                    "nome": nome, "caminho": str(destino), "formato": formato,
                    "arquivos": len(arquivos), "extras": len(extras), "bytes": bytes_,
                    "sha256": sha, "criado": time.time(), "ignorados": ignorados,
                    "estado": t.estado, "teste_ok": bool((t.teste or {}).get("ok")),
                    "relatorio": relatorio,
                }
            except Exception:
                try:
                    if destino.is_dir():
                        shutil.rmtree(destino, ignore_errors=True)
                    else:
                        destino.unlink(missing_ok=True)
                except OSError:
                    pass
                raise
            t.pacote = pacote
            self._log(f"{t.id}: entrega {formato} criada em {destino} "
                      f"({len(arquivos)} arquivo(s), {len(extras)} extra(s))")
            return {"ok": True, **pacote}
