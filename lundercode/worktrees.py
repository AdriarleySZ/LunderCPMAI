"""Paralelismo com merge de verdade: cada agente trabalha num git worktree próprio e a integração passa por teste.

Fluxo: worktrees isolados a partir do HEAD → commit de cada agente → merge de todos num worktree de integração →
juiz de ambiente (testes) NESSE worktree → só então avança o workspace real com fast-forward. Conflito ou teste
vermelho não tocam o workspace; os ramos `lc/<tarefa>/*` ficam preservados para a pessoa inspecionar.
Só ativa com workspace git LIMPO (alterações não commitadas não existiriam nos worktrees); senão avisa e cai
para a pasta compartilhada, como antes.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

AUTOR = ["-c", "user.name=LunderCode", "-c", "user.email=lundercode@localhost", "-c", "commit.gpgsign=false"]


def git(cwd: Path, *args: str, timeout: float = 120.0) -> tuple[bool, str]:
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C"}
    try:
        r = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True, timeout=timeout, env=env, shell=False)
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, str(e)
    return r.returncode == 0, (r.stdout + r.stderr).strip()


def raiz_do_repo(pasta: Path) -> Path | None:
    ok, saida = git(pasta, "rev-parse", "--show-toplevel", timeout=15)
    if not ok:
        return None
    try:
        return Path(saida.splitlines()[0]).resolve()
    except (OSError, IndexError):
        return None


class Worktrees:
    def __init__(self, pasta: Path, tarefa_id: str):
        self.pasta = Path(pasta).resolve()
        self.tid = tarefa_id
        self.base = Path(tempfile.gettempdir()) / "lundercode-wt" / tarefa_id
        self.dirs: dict[str, Path] = {}
        self.head_inicial = ""
        self.branch_principal = ""

    def pode_usar(self) -> tuple[bool, str]:
        raiz = raiz_do_repo(self.pasta)
        if raiz is None or raiz != self.pasta:
            return False, "o workspace não é a raiz de um repositório git"
        ok, saida = git(self.pasta, "status", "--porcelain")
        if not ok:
            return False, "git indisponível"
        if saida.strip():
            return False, "há alterações não commitadas (os agentes não as veriam num worktree)"
        ok, head = git(self.pasta, "rev-parse", "HEAD")
        if not ok:
            return False, "o repositório ainda não tem nenhum commit"
        self.head_inicial = head.strip()
        _, br = git(self.pasta, "rev-parse", "--abbrev-ref", "HEAD")
        self.branch_principal = br.strip()
        return True, ""

    def criar(self, papel: str) -> Path | None:
        destino = self.base / papel
        destino.parent.mkdir(parents=True, exist_ok=True)
        ok, _ = git(self.pasta, "worktree", "add", "-q", "-b", f"lc/{self.tid}/{papel}", str(destino), self.head_inicial)
        if not ok:
            return None
        self.dirs[papel] = destino
        return destino

    def commitar(self, papel: str, mensagem: str) -> bool:
        wt = self.dirs.get(papel)
        if not wt:
            return False
        git(wt, "add", "-A")
        ok, saida = git(wt, *AUTOR, "commit", "-q", "-m", mensagem[:200])
        return ok or "nothing to commit" in saida

    def _tem_mudancas(self, papel: str) -> bool:
        ok, n = git(self.dirs[papel], "rev-list", "--count", f"{self.head_inicial}..HEAD")
        return ok and n.strip().isdigit() and int(n) > 0

    def integrar(self, papeis: list[str], verificar_fn=None) -> dict:
        """Une os ramos num worktree de integração, valida com `verificar_fn(pasta)` e só então avança o workspace."""
        resultado = {"integrado": False, "conflitos": [], "verificacao": None, "branch": f"lc/{self.tid}/integracao",
                     "motivo": "", "papeis_com_mudanca": []}
        com_mudanca = [p for p in papeis if p in self.dirs and self._tem_mudancas(p)]
        resultado["papeis_com_mudanca"] = com_mudanca
        if not com_mudanca:
            resultado.update(integrado=True, motivo="nenhum agente alterou arquivos")
            return resultado
        destino = self.base / "integracao"
        ok, saida = git(self.pasta, "worktree", "add", "-q", "-b", resultado["branch"], str(destino), self.head_inicial)
        if not ok:
            resultado["motivo"] = f"não consegui criar o worktree de integração: {saida[:200]}"
            return resultado
        self.dirs["integracao"] = destino
        for p in com_mudanca:
            ok, saida = git(destino, *AUTOR, "merge", "--no-ff", "-q", "-m", f"integra {p}", f"lc/{self.tid}/{p}")
            if not ok:
                _, lista = git(destino, "diff", "--name-only", "--diff-filter=U")
                resultado["conflitos"] = [l for l in lista.splitlines() if l.strip()] or [saida[:200]]
                git(destino, "merge", "--abort")
                resultado["motivo"] = f"conflito ao integrar '{p}': {', '.join(resultado['conflitos'][:5])}"
                return resultado
        if verificar_fn is not None:
            v = verificar_fn(destino)
            resultado["verificacao"] = v
            if v and v.get("executado") and v.get("ok") is False:
                resultado["motivo"] = "a integração não passou na verificação do ambiente: " + str(v.get("resumo", ""))
                return resultado
        ok, atual = git(self.pasta, "rev-parse", "HEAD")
        _, sujo = git(self.pasta, "status", "--porcelain")
        if not ok or atual.strip() != self.head_inicial or sujo.strip():
            resultado["motivo"] = "o workspace mudou durante a tarefa; integração pronta no ramo " + resultado["branch"]
            return resultado
        ok, saida = git(self.pasta, "merge", "--ff-only", "-q", resultado["branch"])
        if not ok:
            resultado["motivo"] = f"não consegui avançar o workspace: {saida[:200]}"
            return resultado
        resultado["integrado"] = True
        return resultado

    def limpar(self, manter_ramos: bool = False) -> None:
        for papel, wt in list(self.dirs.items()):
            git(self.pasta, "worktree", "remove", "--force", str(wt))
            if not manter_ramos:
                git(self.pasta, "branch", "-D", f"lc/{self.tid}/{papel}")
        git(self.pasta, "worktree", "prune")
        shutil.rmtree(self.base, ignore_errors=True)
        self.dirs.clear()


IGNORAR_COPIA = shutil.ignore_patterns(".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", ".mypy_cache")


def copiar_workspace(pasta: Path, limite_bytes: int = 300 * 1024 * 1024) -> Path:
    """Cópia descartável do workspace para replays e experimentos, sem tocar no original."""
    pasta = Path(pasta).resolve()
    total = 0
    for dentro, dirs, nomes in os.walk(pasta):
        dirs[:] = [d for d in dirs if d not in {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build"}]
        for n in nomes:
            try:
                total += (Path(dentro) / n).stat().st_size
            except OSError:
                continue
            if total > limite_bytes:
                raise ValueError("o workspace é grande demais para copiar com segurança (limite de 300 MB)")
    destino = Path(tempfile.mkdtemp(prefix="lundercode-replay-"))
    shutil.copytree(pasta, destino, ignore=IGNORAR_COPIA, dirs_exist_ok=True)
    return destino
