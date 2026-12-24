"""Mapa do repositório (símbolos e dependências) e busca por relevância.

Em vez de despejar arquivos no prompt, o agente recebe: (1) um mapa compacto dos arquivos mais centrais, e
(2) só os trechos relevantes ao pedido, achados por BM25 sobre símbolos e arquivos — híbrido com embeddings
quando houver um provedor configurado (cai para só-lexical, sem erro, quando não há). Python é analisado
com `ast` (exato); JS/TS por expressões regulares (aproximado, e o mapa diz isso).
"""
from __future__ import annotations

import ast
import hashlib
import json
import math
import os
import re
import time
import unicodedata
import urllib.request
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

IGNORAR = {".git", "node_modules", "__pycache__", ".venv", "venv", "env", "dist", "build", ".mypy_cache",
           ".ruff_cache", ".idea", ".vscode", "vendor", "coverage", ".next", "target"}
EXT_PY = {".py"}
EXT_JS = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}
LIMITE_ARQUIVO = 400_000
LIMITE_ARQUIVOS = 4000
_STOP = {"a", "o", "as", "os", "um", "uma", "de", "do", "da", "dos", "das", "em", "no", "na", "por", "para", "com",
         "que", "se", "e", "ou", "the", "of", "to", "and", "in", "for", "is", "self", "def", "return", "import", "from"}


def _sem_acento(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def tokens(texto: str) -> list[str]:
    """camelCase e snake_case viram palavras separadas: `carregarConfigUsuario` → carregar config usuario."""
    t = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", str(texto))
    return [w for w in re.findall(r"[a-z0-9]{2,}", _sem_acento(t).lower()) if w not in _STOP]


@dataclass
class Simbolo:
    arquivo: str
    nome: str
    tipo: str            # funcao | classe | metodo | const
    linha: int
    fim: int
    assinatura: str = ""
    doc: str = ""


@dataclass
class ArquivoInfo:
    caminho: str
    linguagem: str
    simbolos: list[Simbolo] = field(default_factory=list)
    importa_bruto: list[str] = field(default_factory=list)
    doc: str = ""
    linhas: int = 0
    chave: tuple = (0, 0)


def _analisar_python(rel: str, texto: str) -> ArquivoInfo:
    info = ArquivoInfo(rel, "python", linhas=texto.count("\n") + 1)
    try:
        arvore = ast.parse(texto)
    except (SyntaxError, ValueError):
        return info
    info.doc = (ast.get_docstring(arvore) or "").strip().splitlines()[0][:160] if ast.get_docstring(arvore) else ""

    def assinatura(no) -> str:
        try:
            return f"({ast.unparse(no.args)})"[:140]
        except Exception:
            return "()"

    def visitar(corpo, classe: str = ""):
        for no in corpo:
            if isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef)):
                nome = f"{classe}.{no.name}" if classe else no.name
                info.simbolos.append(Simbolo(rel, nome, "metodo" if classe else "funcao", no.lineno,
                                             getattr(no, "end_lineno", no.lineno), assinatura(no),
                                             (ast.get_docstring(no) or "").strip().split("\n")[0][:160]))
            elif isinstance(no, ast.ClassDef):
                info.simbolos.append(Simbolo(rel, no.name, "classe", no.lineno, getattr(no, "end_lineno", no.lineno),
                                             "", (ast.get_docstring(no) or "").strip().split("\n")[0][:160]))
                visitar(no.body, no.name)
    visitar(arvore.body)
    for no in ast.walk(arvore):
        if isinstance(no, ast.Import):
            info.importa_bruto += [a.name for a in no.names]
        elif isinstance(no, ast.ImportFrom):
            base = "." * (no.level or 0) + (no.module or "")
            info.importa_bruto.append(base)
            info.importa_bruto += [f"{base}.{a.name}" if base.endswith(".") is False else f"{base}{a.name}" for a in no.names]
    return info


_RX_JS_FUNC = re.compile(r"^\s*(?:export\s+(?:default\s+)?)?(?:async\s+)?function\s*\*?\s*([A-Za-z_$][\w$]*)\s*\(([^)]*)\)", re.M)
_RX_JS_CLASS = re.compile(r"^\s*(?:export\s+(?:default\s+)?)?class\s+([A-Za-z_$][\w$]*)", re.M)
_RX_JS_CONST = re.compile(r"^\s*(?:export\s+)?const\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?(?:\(([^)]*)\)|[A-Za-z_$][\w$]*)\s*=>", re.M)
_RX_JS_IMPORT = re.compile(r"""(?:import\s+(?:[^'"]*?\s+from\s+)?|require\(\s*|import\(\s*)['"]([^'"]+)['"]""")


def _analisar_js(rel: str, texto: str) -> ArquivoInfo:
    info = ArquivoInfo(rel, "js", linhas=texto.count("\n") + 1)
    linhas_total = info.linhas
    for rx, tipo in ((_RX_JS_FUNC, "funcao"), (_RX_JS_CLASS, "classe"), (_RX_JS_CONST, "funcao")):
        for m in rx.finditer(texto):
            linha = texto.count("\n", 0, m.start()) + 1
            info.simbolos.append(Simbolo(rel, m.group(1), tipo, linha, min(linhas_total, linha + 30),
                                         f"({(m.group(2) or '').strip()[:100]})" if m.lastindex and m.lastindex >= 2 else ""))
    info.simbolos.sort(key=lambda s: s.linha)
    for i, s in enumerate(info.simbolos):      # o fim de cada símbolo é o começo do próximo (aproximação)
        s.fim = (info.simbolos[i + 1].linha - 1) if i + 1 < len(info.simbolos) else linhas_total
    info.importa_bruto = [m.group(1) for m in _RX_JS_IMPORT.finditer(texto)]
    primeira = re.match(r"\s*/\*+\s*(.+?)\s*\*/|\s*//\s*(.+)", texto)
    if primeira:
        info.doc = (primeira.group(1) or primeira.group(2) or "")[:160]
    return info


class Embedder:
    """Provedor de embeddings compatível com OpenAI (/embeddings). Sem configuração, não é usado."""

    def __init__(self, url_base: str, modelo: str, chave: str = "", cache: Path | None = None, timeout: float = 20.0):
        self.url = url_base.rstrip("/") + "/embeddings"
        self.modelo, self.chave, self.timeout = modelo, chave, timeout
        self.cache = cache
        self._mem: dict[str, list[float]] = {}
        if cache and cache.is_file():
            try:
                self._mem = json.loads(cache.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                self._mem = {}

    def _chave_cache(self, t: str) -> str:
        return hashlib.sha1((self.modelo + "\0" + t).encode("utf-8")).hexdigest()

    def vetores(self, textos: list[str]) -> list[list[float]] | None:
        falta = [t for t in textos if self._chave_cache(t) not in self._mem]
        for i in range(0, len(falta), 32):
            lote = falta[i:i + 32]
            req = urllib.request.Request(self.url, data=json.dumps({"model": self.modelo, "input": lote}).encode(),
                                         headers={"Content-Type": "application/json",
                                                  **({"Authorization": "Bearer " + self.chave} if self.chave else {})})
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as r:      # noqa: S310 (URL do próprio usuário)
                    dados = json.loads(r.read().decode("utf-8"))["data"]
            except Exception:
                return None
            for t, d in zip(lote, dados):
                self._mem[self._chave_cache(t)] = d["embedding"]
        if falta and self.cache:
            try:
                self.cache.write_text(json.dumps(self._mem), encoding="utf-8")
            except OSError:
                pass
        return [self._mem[self._chave_cache(t)] for t in textos]


def _cos(a: list[float], b: list[float]) -> float:
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(x * x for x in b))
    return sum(x * y for x, y in zip(a, b)) / (na * nb) if na and nb else 0.0


class Mapa:
    def __init__(self, raiz: Path, embedder: Embedder | None = None):
        self.raiz = Path(raiz).resolve()
        self.embedder = embedder
        self.arquivos: dict[str, ArquivoInfo] = {}
        self.deps: dict[str, set[str]] = {}
        self.reversas: dict[str, set[str]] = defaultdict(set)
        self.truncado = False
        self._docs: list[dict] = []
        self._df: Counter = Counter()
        self._tam_medio = 1.0

    # ---------- construção (incremental por tamanho+mtime) ----------

    def _listar(self) -> list[Path]:
        achados: list[Path] = []
        prazo = time.monotonic() + 8.0          # workspace pode ser a home inteira: não varre para sempre
        visitados = 0
        for dentro, dirs, nomes in os.walk(self.raiz):
            visitados += 1
            if visitados > 20000 or time.monotonic() > prazo:
                self.truncado = True
                break
            dirs[:] = sorted(d for d in dirs if d not in IGNORAR and not d.startswith("."))
            for n in sorted(nomes):
                p = Path(dentro) / n
                if p.suffix in EXT_PY | EXT_JS and not n.endswith(".min.js"):
                    achados.append(p)
                if len(achados) >= LIMITE_ARQUIVOS:
                    self.truncado = True
                    return achados
        return achados

    def construir(self) -> "Mapa":
        vistos = set()
        for p in self._listar():
            rel = p.relative_to(self.raiz).as_posix()
            try:
                st = p.stat()
            except OSError:
                continue
            if st.st_size > LIMITE_ARQUIVO:
                continue
            vistos.add(rel)
            chave = (st.st_size, st.st_mtime_ns)
            antigo = self.arquivos.get(rel)
            if antigo and antigo.chave == chave:
                continue
            try:
                texto = p.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            info = _analisar_python(rel, texto) if p.suffix in EXT_PY else _analisar_js(rel, texto)
            info.chave = chave
            self.arquivos[rel] = info
        for rel in list(self.arquivos):
            if rel not in vistos:
                del self.arquivos[rel]
        self._resolver_deps()
        self._indexar()
        return self

    def _resolver_deps(self) -> None:
        por_modulo: dict[str, str] = {}
        for rel in self.arquivos:
            if rel.endswith(".py"):
                mod = rel[:-3].replace("/", ".")
                por_modulo[mod] = rel
                if mod.endswith(".__init__"):
                    por_modulo[mod[:-9]] = rel
        self.deps, self.reversas = {}, defaultdict(set)
        for rel, info in self.arquivos.items():
            alvo: set[str] = set()
            pasta = Path(rel).parent
            for bruto in info.importa_bruto:
                if info.linguagem == "python":
                    nome = bruto
                    if bruto.startswith("."):
                        pontos = len(bruto) - len(bruto.lstrip("."))
                        base = list(pasta.parts)[:len(pasta.parts) - (pontos - 1)] if pontos > 1 else list(pasta.parts)
                        nome = ".".join(base + ([bruto.lstrip(".")] if bruto.lstrip(".") else []))
                    for cand in (nome, nome.rsplit(".", 1)[0] if "." in nome else nome):
                        if cand in por_modulo and por_modulo[cand] != rel:
                            alvo.add(por_modulo[cand])
                            break
                elif bruto.startswith("."):
                    base = (pasta / bruto).as_posix()
                    base = os.path.normpath(base).replace("\\", "/")
                    for suf in ("", ".js", ".jsx", ".ts", ".tsx", "/index.js", "/index.ts"):
                        if base + suf in self.arquivos and base + suf != rel:
                            alvo.add(base + suf)
                            break
            self.deps[rel] = alvo
            for a in alvo:
                self.reversas[a].add(rel)

    # ---------- índice BM25 ----------

    def _indexar(self) -> None:
        docs = []
        for rel, info in self.arquivos.items():
            docs.append({"tipo": "arquivo", "arquivo": rel, "linha": 1, "fim": min(info.linhas, 40),
                         "toks": tokens(rel.replace("/", " ") + " " + info.doc + " " +
                                        " ".join(s.nome for s in info.simbolos[:60])), "rotulo": rel})
            for s in info.simbolos:
                docs.append({"tipo": "simbolo", "arquivo": rel, "linha": s.linha, "fim": s.fim,
                             "toks": tokens(f"{s.nome} {s.nome} {s.doc} {s.assinatura} {rel.replace('/', ' ')}"),
                             "rotulo": f"{rel}:{s.linha} {s.tipo} {s.nome}{s.assinatura}"})
        self._docs = docs
        self._df = Counter(t for d in docs for t in set(d["toks"]))
        self._tam_medio = (sum(len(d["toks"]) for d in docs) / len(docs)) if docs else 1.0

    def _bm25(self, consulta: list[str], d: dict, k1: float = 1.5, b: float = 0.75) -> float:
        n = len(self._docs)
        freq = Counter(d["toks"])
        pontos = 0.0
        for t in set(consulta):
            if t not in freq:
                continue
            idf = math.log(1 + (n - self._df[t] + 0.5) / (self._df[t] + 0.5))
            f = freq[t]
            pontos += idf * (f * (k1 + 1)) / (f + k1 * (1 - b + b * len(d["toks"]) / self._tam_medio))
        return pontos

    def buscar(self, consulta: str, k: int = 8) -> list[dict]:
        q = tokens(consulta)
        if not q or not self._docs:
            return []
        lexical = sorted(((self._bm25(q, d), i) for i, d in enumerate(self._docs)), reverse=True)
        lexical = [(p, i) for p, i in lexical if p > 0][:60]
        rank = {i: 1 / (60 + pos) for pos, (_, i) in enumerate(lexical)}       # fusão por RRF
        if self.embedder is not None and lexical:
            cand = [i for _, i in lexical]
            vets = self.embedder.vetores([consulta] + [self._docs[i]["rotulo"] for i in cand])
            if vets:
                sims = sorted(((_cos(vets[0], v), i) for v, i in zip(vets[1:], cand)), reverse=True)
                for pos, (_, i) in enumerate(sims):
                    rank[i] = rank.get(i, 0) + 1 / (60 + pos)
        melhores = sorted(rank.items(), key=lambda x: -x[1])
        vistos, saida = set(), []
        for i, pt in melhores:
            d = self._docs[i]
            chave = (d["arquivo"], d["linha"])
            if chave in vistos:
                continue
            vistos.add(chave)
            saida.append({**{x: d[x] for x in ("tipo", "arquivo", "linha", "fim", "rotulo")}, "pontos": round(pt, 5)})
            if len(saida) >= k:
                break
        return saida

    # ---------- saída para o prompt ----------

    def centralidade(self) -> list[tuple[str, int]]:
        return sorted(((r, len(self.reversas.get(r, ()))) for r in self.arquivos), key=lambda x: (-x[1], x[0]))

    def resumo_texto(self, limite: int = 2500, max_simbolos: int = 6) -> str:
        linhas = []
        for rel, grau in self.centralidade():
            info = self.arquivos[rel]
            simb = ", ".join(s.nome for s in info.simbolos[:max_simbolos] if "." not in s.nome or s.tipo == "classe")
            dep = f" | usado por {grau}" if grau else ""
            linhas.append(f"- {rel} ({info.linhas}l{dep}){': ' + simb if simb else ''}")
        texto, total = [], 0
        for l in linhas:
            if total + len(l) > limite:
                texto.append(f"... +{len(linhas) - len(texto)} arquivos (use a busca)")
                break
            texto.append(l)
            total += len(l) + 1
        return "\n".join(texto)

    def trecho(self, arquivo: str, linha: int, fim: int, max_linhas: int = 40) -> str:
        try:
            linhas = (self.raiz / arquivo).read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            return ""
        seg = linhas[max(0, linha - 1):min(len(linhas), max(fim, linha), linha - 1 + max_linhas)]
        return "\n".join(seg)

    def contexto(self, consulta: str, orcamento: int = 7000, k: int = 6) -> str:
        if not self.arquivos:
            return ""
        partes = ["Mapa do repositório (arquivos mais centrais; "
                  + ("JS/TS é análise aproximada)" if any(a.linguagem == "js" for a in self.arquivos.values()) else "Python via ast)")
                  + ":", self.resumo_texto(min(2200, orcamento // 3))]
        gasto = len(partes[0]) + len(partes[1])
        hits = self.buscar(consulta, k)
        if hits:
            partes.append("\nTrechos mais relevantes ao pedido (leia o arquivo inteiro só se precisar):")
        for h in hits:
            corpo = self.trecho(h["arquivo"], h["linha"], h["fim"])
            if not corpo:
                continue
            quem = sorted(self.reversas.get(h["arquivo"], ()))[:4]
            usa = sorted(self.deps.get(h["arquivo"], ()))[:4]
            bloco = (f"\n### {h['rotulo']}\n```\n{corpo}\n```"
                     + (f"\nimportado por: {', '.join(quem)}" if quem else "")
                     + (f"\nimporta: {', '.join(usa)}" if usa else ""))
            if gasto + len(bloco) > orcamento:
                break
            partes.append(bloco)
            gasto += len(bloco)
        return "\n".join(partes)

    def impacto(self, arquivo: str) -> list[str]:
        """Arquivos que dependem (direta ou indiretamente) de `arquivo`: o que revalidar depois de mexer nele."""
        visto, fila = set(), [arquivo]
        while fila:
            for r in self.reversas.get(fila.pop(), ()):
                if r not in visto:
                    visto.add(r)
                    fila.append(r)
        return sorted(visto)


def assinatura_arquivos(raiz: Path, limite: int = 6000) -> dict[str, tuple[int, int]]:
    """path → (tamanho, mtime_ns): comparar antes/depois dá a lista de arquivos que o agente mexeu."""
    saida: dict[str, tuple[int, int]] = {}
    for dentro, dirs, nomes in os.walk(raiz):
        dirs[:] = [d for d in dirs if d not in IGNORAR]
        for n in nomes:
            p = Path(dentro) / n
            try:
                st = p.stat()
            except OSError:
                continue
            saida[p.relative_to(raiz).as_posix()] = (st.st_size, st.st_mtime_ns)
            if len(saida) >= limite:
                return saida
    return saida


def arquivos_alterados(antes: dict, depois: dict) -> list[str]:
    return sorted({k for k in depois if antes.get(k) != depois[k]} | {k for k in antes if k not in depois})
