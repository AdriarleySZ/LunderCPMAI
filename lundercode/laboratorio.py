"""Estado do Laboratório: arquivos alterados, diffs, checkpoints, testes e eventos.

Tudo parte do workspace autorizado (Ajustes → Laboratório). Caminhos são resolvidos e conferidos;
nada fora da árvore é lido, listado ou restaurado. Operações destrutivas exigem `confirmado=True`
(a rota só repassa isso depois de uma confirmação explícita da interface).
"""

import difflib
import hashlib
import json
import os
import shutil
import subprocess
import time
import uuid
import zipfile
from collections import deque
from pathlib import Path

from . import seguranca
from .config import pasta_dados
from .core.compat import pasta_de_trabalho

IGNORAR = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", ".lundercode", ".lundercode-work",
           ".mypy_cache", ".pytest_cache", ".ruff_cache", "target", "bin", "obj"}
LIMITE_CHECKPOINT = 120 * 1024 * 1024      # 120 MB por checkpoint
LIMITE_ARQUIVO = 4 * 1024 * 1024


def _git(pasta: Path, *args, timeout: float = 20) -> tuple[int, str]:
    try:
        r = subprocess.run(["git", "-C", str(pasta), *args], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout,
                           creationflags=(subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0))
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except (OSError, subprocess.SubprocessError):
        return 127, ""


def _eh_repo(pasta: Path) -> bool:
    codigo, saida = _git(pasta, "rev-parse", "--is-inside-work-tree")
    return codigo == 0 and saida.strip().startswith("true")


def _hash(caminho: Path) -> str:
    h = hashlib.sha1()
    try:
        with open(caminho, "rb") as f:
            for bloco in iter(lambda: f.read(65536), b""):
                h.update(bloco)
        return h.hexdigest()
    except OSError:
        return ""


class Laboratorio:
    def __init__(self, cfg, registro=None, orquestrador=None, preview=None, esquadrao=None):
        self.cfg = cfg
        self.registro = registro
        self.orquestrador = orquestrador
        self.preview = preview
        self.esquadrao = esquadrao
        self.eventos: deque = deque(maxlen=400)
        self._seq = 0
        self._trava_hash = __import__("threading").Lock()
        self.ultimo_teste: dict | None = None
        self._pasta_checkpoints = pasta_dados() / "laboratorio" / "checkpoints"
        self._pasta_checkpoints.mkdir(parents=True, exist_ok=True)

    # ---------- infraestrutura ----------

    def pasta(self) -> Path:
        return pasta_de_trabalho(self.cfg)

    def _segredos(self) -> list[str]:
        chaves = []
        for k in ("router9_chave", "gemini_chave", "virustotal_chave", "voz_clone_chave", "tts_chave"):
            v = str(self.cfg.get(k, "") or "")
            if v:
                chaves.append(v)
        return chaves

    def _log(self, tipo: str, texto: str, dados: dict | None = None) -> None:
        self._seq += 1
        ev = {"seq": self._seq, "t": time.time(), "tipo": tipo, "texto": seguranca.redigir(texto, self._segredos())[:2000]}
        if dados:
            ev["dados"] = dados
        self.eventos.append(ev)

    def _dentro(self, caminho: str) -> Path | None:
        return seguranca.dentro_de(self.pasta(), caminho)

    def _executar(self, programa: str, args: list[str], timeout: float) -> dict:
        return seguranca.executar_seguro(
            programa, args, self.pasta(), timeout=timeout,
            extras=str(self.cfg.get("lab_comandos_permitidos", "") or ""), segredos=self._segredos())

    # ---------- arquivos ----------

    def alteracoes(self) -> dict:
        pasta = self.pasta()
        if _eh_repo(pasta):
            codigo, saida = _git(pasta, "status", "--porcelain=v1", "-z")
            if codigo == 0:
                itens = []
                bruto = saida.split("\0")
                i = 0
                while i < len(bruto):
                    linha = bruto[i]
                    i += 1
                    if len(linha) < 4:
                        continue
                    cod, caminho = linha[:2], linha[3:]
                    estado = "modificado"
                    if "??" in cod:
                        estado = "novo"
                    elif "D" in cod:
                        estado = "removido"
                    elif "A" in cod:
                        estado = "novo"
                    elif "R" in cod and i < len(bruto):
                        caminho = bruto[i]
                        i += 1
                        estado = "renomeado"
                    itens.append({"caminho": caminho, "estado": estado, "codigo": cod})
                return {"ok": True, "fonte": "git", "lista": itens[:400], "total": len(itens)}
        # sem git: compara com o checkpoint mais recente (se houver)
        ultimo = self.checkpoints(1)
        if ultimo:
            lista = self._comparar_com_checkpoint(ultimo[0]["id"])
            return {"ok": True, "fonte": "checkpoint", "lista": lista, "total": len(lista)}
        return {"ok": True, "fonte": "nenhuma", "lista": [],
                "aviso": "sem git e sem checkpoint: crie um checkpoint para acompanhar alterações"}

    def _comparar_com_checkpoint(self, id_: str) -> list[dict]:
        pasta = self.pasta()
        manifesto = self._ler_manifesto(id_)
        if not manifesto:
            return []
        atual = self._manifesto_atual(pasta)
        antes = manifesto.get("arquivos", {})
        lista = []
        for caminho, h in atual.items():
            if caminho not in antes:
                lista.append({"caminho": caminho, "estado": "novo"})
            elif antes[caminho] != h:
                lista.append({"caminho": caminho, "estado": "modificado"})
        for caminho in antes:
            if caminho not in atual:
                lista.append({"caminho": caminho, "estado": "removido"})
        return lista[:400]

    def diff(self, caminho: str) -> dict:
        pasta = self.pasta()
        alvo = self._dentro(caminho)
        if not alvo or not alvo.is_file():
            return {"ok": False, "erro": "arquivo fora do workspace ou inexistente"}
        if alvo.stat().st_size > LIMITE_ARQUIVO:
            return {"ok": False, "erro": "arquivo grande demais para mostrar o diff (4 MB)"}
        rel = os.path.relpath(alvo, pasta).replace("\\", "/")
        if _eh_repo(pasta):
            codigo, saida = _git(pasta, "diff", "HEAD", "--", rel)
            if codigo == 0 and saida.strip():
                return {"ok": True, "fonte": "git", "caminho": rel, "diff": seguranca.redigir(saida, self._segredos())[:200000]}
        # compara com o checkpoint mais recente que tiver o arquivo
        for cp in self.checkpoints(6):
            antes = self._ler_arquivo_checkpoint(cp["id"], rel)
            if antes is None:
                continue
            try:
                agora = alvo.read_text(encoding="utf-8", errors="replace")
            except OSError:
                return {"ok": False, "erro": "não consegui ler o arquivo"}
            d = list(difflib.unified_diff(antes.splitlines(), agora.splitlines(),
                                          fromfile=f"{rel} (checkpoint {cp['id']})", tofile=rel, lineterm=""))
            return {"ok": True, "fonte": f"checkpoint {cp['id']}", "caminho": rel,
                    "diff": seguranca.redigir("\n".join(d), self._segredos())[:200000]}
        try:
            texto = alvo.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return {"ok": False, "erro": "não consegui ler o arquivo"}
        return {"ok": True, "fonte": "arquivo atual", "caminho": rel,
                "diff": "\n".join(f"+ {l}" for l in texto.splitlines()[:2000])}

    # ---------- checkpoints ----------

    def _manifesto_atual(self, pasta: Path) -> dict:
        arquivos = {}
        total = 0
        for raiz, dirs, arqs in os.walk(pasta):
            dirs[:] = [d for d in dirs if d not in IGNORAR]
            for nome in arqs:
                caminho = Path(raiz) / nome
                try:
                    if caminho.is_symlink() or caminho.stat().st_size > LIMITE_ARQUIVO:
                        continue
                except OSError:
                    continue
                rel = os.path.relpath(caminho, pasta).replace("\\", "/")
                arquivos[rel] = _hash(caminho)
                total += 1
                if total >= 8000:
                    return arquivos
        return arquivos

    def criar_checkpoint(self, mensagem: str = "") -> dict:
        pasta = self.pasta()
        if not pasta.is_dir():
            return {"ok": False, "erro": "workspace inexistente"}
        id_ = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:4]
        destino = self._pasta_checkpoints / id_
        destino.mkdir(parents=True, exist_ok=True)
        manifesto = self._manifesto_atual(pasta)
        try:
            with zipfile.ZipFile(destino / "arquivos.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
                total = 0
                for rel in manifesto:
                    origem = pasta / rel
                    try:
                        tamanho = origem.stat().st_size
                    except OSError:
                        continue
                    if total + tamanho > LIMITE_CHECKPOINT:
                        break
                    z.write(origem, rel)
                    total += tamanho
            (destino / "manifesto.json").write_text(json.dumps(
                {"id": id_, "pasta": str(pasta), "mensagem": str(mensagem)[:300], "criado": time.time(),
                 "arquivos": manifesto, "bytes": total}, ensure_ascii=False), encoding="utf-8")
        except (OSError, zipfile.BadZipFile) as e:
            shutil.rmtree(destino, ignore_errors=True)
            return {"ok": False, "erro": f"não consegui criar o checkpoint: {e}"}
        self._podar()
        self._log("checkpoint", f"checkpoint {id_} com {len(manifesto)} arquivo(s)", {"id": id_})
        return {"ok": True, "id": id_, "arquivos": len(manifesto), "bytes": total}

    def _ler_manifesto(self, id_: str) -> dict | None:
        arq = self._pasta_checkpoints / str(id_) / "manifesto.json"
        try:
            return json.loads(arq.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def _ler_arquivo_checkpoint(self, id_: str, rel: str) -> str | None:
        arq = self._pasta_checkpoints / str(id_) / "arquivos.zip"
        try:
            with zipfile.ZipFile(arq) as z:
                return z.read(rel).decode("utf-8", "replace")
        except (OSError, KeyError, zipfile.BadZipFile):
            return None

    def checkpoints(self, limite: int = 12) -> list[dict]:
        itens = []
        try:
            for pasta in sorted(self._pasta_checkpoints.iterdir(), reverse=True):
                if not pasta.is_dir():
                    continue
                m = self._ler_manifesto(pasta.name)
                if not m:
                    continue
                itens.append({"id": m.get("id", pasta.name), "criado": m.get("criado", 0),
                              "mensagem": m.get("mensagem", ""), "arquivos": len(m.get("arquivos", {})),
                              "bytes": m.get("bytes", 0), "pasta": m.get("pasta", "")})
                if len(itens) >= limite:
                    break
        except OSError:
            pass
        return itens

    def restaurar_checkpoint(self, id_: str, confirmado: bool = False) -> dict:
        if not confirmado:
            return {"ok": False, "erro": "restaurar apaga alterações: confirme explicitamente",
                    "requer_confirmacao": True}
        m = self._ler_manifesto(id_)
        if not m:
            return {"ok": False, "erro": "checkpoint não existe"}
        pasta = self.pasta()
        if str(m.get("pasta")) and Path(str(m.get("pasta"))).resolve() != pasta:
            return {"ok": False, "erro": "o checkpoint é de outro workspace"}
        # segurança: guarda o estado atual antes de sobrescrever
        atual = self.criar_checkpoint(f"antes de restaurar {id_}")
        arq = self._pasta_checkpoints / str(id_) / "arquivos.zip"
        restaurados = 0
        try:
            with zipfile.ZipFile(arq) as z:
                for info in z.infolist():
                    alvo = seguranca.dentro_de(pasta, info.filename)
                    if not alvo or info.is_dir():
                        continue
                    alvo.parent.mkdir(parents=True, exist_ok=True)
                    with z.open(info) as src, open(alvo, "wb") as dst:
                        shutil.copyfileobj(src, dst)
                    restaurados += 1
        except (OSError, zipfile.BadZipFile) as e:
            return {"ok": False, "erro": f"falha ao restaurar: {e}", "checkpoint_atual": atual.get("id")}
        self._log("checkpoint", f"restaurado {id_} ({restaurados} arquivo(s))")
        if self.registro:
            self.registro.registrar("lab:restaurar", f"{id_} em {pasta}")
        return {"ok": True, "restaurados": restaurados, "checkpoint_atual": atual.get("id")}

    def _podar(self) -> None:
        limite = max(1, int(self.cfg.get("lab_checkpoints", 12) or 12))
        try:
            pastas = sorted((p for p in self._pasta_checkpoints.iterdir() if p.is_dir()), reverse=True)
            for antiga in pastas[limite:]:
                shutil.rmtree(antiga, ignore_errors=True)
        except OSError:
            pass

    # ---------- testes ----------

    def comando_testes(self) -> list[str] | None:
        definido = str(self.cfg.get("lab_comando_testes", "") or "").strip()
        if definido:
            import shlex
            try:
                partes = shlex.split(definido, posix=(os.name != "nt"))
            except ValueError:
                return None
            return partes or None
        pasta = self.pasta()
        pkg = pasta / "package.json"
        if pkg.is_file():
            try:
                dados = json.loads(pkg.read_text(encoding="utf-8"))
                if isinstance(dados.get("scripts"), dict) and dados["scripts"].get("test"):
                    return ["npm", "test", "--silent"]
            except (OSError, ValueError):
                pass
        if (pasta / "tests").is_dir():
            return ["python", "-m", "unittest", "discover", "-s", "tests", "-p", "test_*.py"]
        if (pasta / "pytest.ini").is_file() or (pasta / "pyproject.toml").is_file() or (pasta / "setup.cfg").is_file():
            return ["python", "-m", "pytest", "-q"]
        return None

    def executar_testes(self, comando: str = "") -> dict:
        partes = None
        if comando.strip():
            import shlex
            try:
                partes = shlex.split(comando.strip(), posix=(os.name != "nt"))
            except ValueError:
                return {"ok": False, "erro": "comando de testes inválido"}
        else:
            partes = self.comando_testes()
        if not partes:
            return {"ok": False, "erro": "não sei como rodar os testes deste projeto; defina o comando em Ajustes → Laboratório",
                    "executado": False}
        ok, motivo = seguranca.comando_permitido(partes[0], partes[1:], str(self.cfg.get("lab_comandos_permitidos", "") or ""))
        if not ok:
            return {"ok": False, "erro": motivo, "executado": False}
        inicio = time.time()
        r = seguranca.executar_seguro(partes[0], partes[1:], self.pasta(),
                                      timeout=float(self.cfg.get("lab_timeout_s", 900) or 900),
                                      extras=str(self.cfg.get("lab_comandos_permitidos", "") or ""),
                                      segredos=self._segredos())
        texto = r["saida"]
        import re as _re
        m = _re.search(r"Ran\s+(\d+)\s+tests?", texto)
        total = int(m.group(1)) if m else None
        falhas = len(_re.findall(r"^(?:FAIL|ERROR):", texto, _re.MULTILINE))
        ignorados = 0
        mi = _re.search(r"skipped=(\d+)", texto)
        if mi:
            ignorados = int(mi.group(1))
        aprovados = None
        if total is not None:
            aprovados = max(0, total - falhas - ignorados)
        resultado = {
            "ok": bool(r["ok"]), "executado": True, "comando": " ".join(partes),
            "codigo": r["codigo"], "erro": r["erro"], "duracao_s": round(time.time() - inicio, 1),
            "total": total, "aprovados": aprovados, "falhas": falhas, "ignorados": ignorados,
            "quando": time.time(), "log": texto[-60000:], "truncado": r["truncado"],
        }
        self.ultimo_teste = resultado
        self._log("testes", f"{'ok' if resultado['ok'] else 'falhou'}: {resultado['comando']}",
                  {"total": total, "falhas": falhas})
        return resultado

    # ---------- estado geral ----------

    def estado(self) -> dict:
        d = {
            "workspace": str(self.pasta()),
            "core": self.orquestrador.disponivel() if self.orquestrador else {},
            "tarefas": self.orquestrador.listar() if self.orquestrador else [],
            "arquivos": self.alteracoes(),
            "checkpoints": self.checkpoints(8),
            "testes": self.ultimo_teste,
            "comando_testes": " ".join(self.comando_testes() or []),
            "preview": self.preview.estado() if self.preview else {},
            "esquadrao": self.esquadrao.estado() if self.esquadrao else {},
            "eventos": list(self.eventos)[-60:],
            "seguranca": seguranca.auditar_laboratorio(self.cfg),
        }
        return d

    def eventos_desde(self, desde: int = 0) -> list[dict]:
        return [e for e in list(self.eventos) if e["seq"] > int(desde)]

    def fechar(self) -> None:
        if self.esquadrao:
            self.esquadrao.fechar()
        if self.preview:
            self.preview.fechar()
        if self.orquestrador:
            self.orquestrador.fechar()
