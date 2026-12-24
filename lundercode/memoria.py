"""Memória persistente do projeto — o "Brain" da LunderCode.

Guarda fatos, decisões, preferências, tarefas, erros e referências em SQLite local. Cada registro
pertence a um projeto (a pasta de trabalho ativa) e carrega origem, tipo, datas e relações. A IA
recebe apenas os registros relevantes para a pergunta; o restante continua consultável na interface.

Não há embeddings nem serviço externo: a busca é lexical, determinística e auditável. Isso mantém a
memória offline, barata e compatível com a arquitetura de biblioteca padrão do projeto.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import threading
import unicodedata
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .config import pasta_dados

CATEGORIAS = {
    "contexto": "Contexto e objetivo",
    "arquitetura": "Arquitetura e tecnologias",
    "preferencias": "Preferências e convenções",
    "decisoes": "Decisões técnicas",
    "tarefas": "Tarefas e próximos passos",
    "erros": "Erros e aprendizados",
    "referencias": "Referências e documentação",
}

TIPOS = {
    "fato": "Confirmado",
    "inferencia": "Inferência",
    "desatualizado": "Desatualizado",
}

VIGENCIA_PADRAO_DIAS = {          # quanto tempo cada tipo de memória merece confiança sem ser revalidada
    "contexto": 180, "arquitetura": 120, "preferencias": 365, "decisoes": 270,
    "tarefas": 21, "erros": 120, "referencias": 365,
}

LIMITE_TITULO = 160
LIMITE_CONTEUDO = 12000
LIMITE_CONTEXTO = 4200

_STOP = {
    "a", "o", "as", "os", "um", "uma", "de", "do", "da", "dos", "das", "em", "no", "na", "nos", "nas",
    "por", "para", "com", "sem", "que", "se", "e", "ou", "ao", "aos", "à", "às", "é", "são", "ser",
    "como", "mais", "menos", "muito", "pouco", "já", "não", "sim", "the", "of", "to", "and", "in",
    "on", "for", "with", "is", "are", "be", "this", "that", "it", "as", "at", "by", "from",
}


class ErroMemoria(Exception):
    def __init__(self, mensagem: str, codigo: int = 400):
        super().__init__(mensagem)
        self.codigo = codigo


def _agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", str(texto or "")) if unicodedata.category(c) != "Mn").lower()


def _termos(texto: str) -> list[str]:
    return [p for p in re.findall(r"[a-z0-9_]{2,}", _sem_acento(texto)) if p not in _STOP][:40]


def _lista(valor, limite: int = 30) -> list[str]:
    if isinstance(valor, str):
        valor = [p.strip() for p in re.split(r"[\n,]", valor)]
    if not isinstance(valor, (list, tuple)):
        return []
    saida = []
    for item in valor:
        s = str(item or "").strip()
        if s and s not in saida:
            saida.append(s[:240])
        if len(saida) >= limite:
            break
    return saida


def _json_lista(valor) -> str:
    return json.dumps(_lista(valor), ensure_ascii=False)


def _ler_lista(valor) -> list[str]:
    try:
        d = json.loads(valor or "[]")
        return _lista(d)
    except (TypeError, ValueError):
        return []


def projeto_ativo(cfg) -> Path:
    bruto = str(cfg.get("lab_pasta") or "").strip() or str(cfg.get("pasta_trabalho") or "").strip()
    p = Path(bruto).expanduser()
    try:
        return p.resolve()
    except OSError:
        return p.absolute()


class Memoria:
    def __init__(self, cfg):
        self.cfg = cfg
        arquivo = str(cfg.get("memoria_arquivo") or "").strip()
        self.arquivo = Path(arquivo).expanduser() if arquivo else (pasta_dados() / "memoria.db")
        self.arquivo.parent.mkdir(parents=True, exist_ok=True)
        self._trava = threading.Lock()
        self._criar()

    # ---------- banco ----------

    def _conectar(self) -> sqlite3.Connection:
        con = sqlite3.connect(str(self.arquivo), timeout=12)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("PRAGMA foreign_keys=ON")
        return con

    def _criar(self) -> None:
        with self._trava:
            con = self._conectar()
            try:
                con.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS memorias (
                        id TEXT PRIMARY KEY,
                        projeto TEXT NOT NULL,
                        categoria TEXT NOT NULL,
                        titulo TEXT NOT NULL,
                        conteudo TEXT NOT NULL,
                        tipo TEXT NOT NULL DEFAULT 'fato',
                        fonte TEXT NOT NULL DEFAULT '',
                        arquivos TEXT NOT NULL DEFAULT '[]',
                        tags TEXT NOT NULL DEFAULT '[]',
                        relacoes TEXT NOT NULL DEFAULT '[]',
                        fixado INTEGER NOT NULL DEFAULT 0,
                        criado_em TEXT NOT NULL,
                        atualizado_em TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_memorias_projeto ON memorias(projeto);
                    CREATE INDEX IF NOT EXISTS idx_memorias_atualizado ON memorias(projeto, atualizado_em);
                    CREATE TABLE IF NOT EXISTS memoria_historico (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        memoria_id TEXT NOT NULL,
                        projeto TEXT NOT NULL,
                        acao TEXT NOT NULL,
                        dados TEXT NOT NULL,
                        quando TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_historico_memoria ON memoria_historico(memoria_id);
                    """
                )
                colunas = {r[1] for r in con.execute("PRAGMA table_info(memorias)").fetchall()}
                for nome, ddl in (("vigencia_dias", "INTEGER NOT NULL DEFAULT 0"),
                                  ("verificado_em", "TEXT NOT NULL DEFAULT ''"),
                                  ("hashes", "TEXT NOT NULL DEFAULT '{}'")):
                    if nome not in colunas:
                        con.execute(f"ALTER TABLE memorias ADD COLUMN {nome} {ddl}")
                con.commit()
            finally:
                con.close()

    def _exec(self, sql: str, params=(), fetch: bool = False):
        with self._trava:
            con = self._conectar()
            try:
                cur = con.execute(sql, params)
                con.commit()
                return cur.fetchall() if fetch else None
            finally:
                con.close()

    # ---------- projeto e serialização ----------

    def projeto(self) -> dict:
        p = projeto_ativo(self.cfg)
        try:
            chave = os.path.normcase(str(p.resolve()))
        except OSError:
            chave = os.path.normcase(str(p))
        # Sem workspace definido, a pasta de trabalho padrão é a pasta pessoal. Nesse caso a análise
        # fica bloqueada: varrer o perfil inteiro do usuário e salvar nomes de arquivos não é aceitável.
        try:
            casa = os.path.normcase(str(Path.home().resolve()))
        except OSError:
            casa = os.path.normcase(str(Path.home()))
        pessoal = (not str(self.cfg.get("lab_pasta") or "").strip()) and chave == casa
        return {"chave": chave, "caminho": str(p), "nome": p.name or str(p), "existe": p.is_dir(),
                "pessoal": pessoal}

    def _item(self, linha: sqlite3.Row, projeto: dict) -> dict:
        arquivos = _ler_lista(linha["arquivos"])
        ausentes = []
        if projeto["existe"]:
            for rel in arquivos[:30]:
                if "://" in rel or rel.startswith("memoria:"):
                    continue
                try:
                    if not (Path(projeto["caminho"]) / rel).exists():
                        ausentes.append(rel)
                except OSError:
                    ausentes.append(rel)
        tipo = str(linha["tipo"] or "fato")
        validade, motivo_validade = self._validade(linha, projeto)
        return {
            "validade": validade,
            "motivo_validade": motivo_validade,
            "vigencia_dias": self._vigencia(linha),
            "verificado_em": linha["verificado_em"],
            "id": linha["id"],
            "categoria": linha["categoria"],
            "categoria_nome": CATEGORIAS.get(linha["categoria"], linha["categoria"]),
            "titulo": linha["titulo"],
            "conteudo": linha["conteudo"],
            "tipo": tipo,
            "tipo_nome": TIPOS.get(tipo, tipo),
            "fonte": linha["fonte"],
            "arquivos": arquivos,
            "arquivos_ausentes": ausentes,
            "tags": _ler_lista(linha["tags"]),
            "relacoes": _ler_lista(linha["relacoes"]),
            "fixado": bool(linha["fixado"]),
            "criado_em": linha["criado_em"],
            "atualizado_em": linha["atualizado_em"],
            "precisa_revisao": tipo == "desatualizado" or bool(ausentes) or validade != "vigente",
        }

    # ---------- validade: memória velha e errada piora as respostas ----------

    @staticmethod
    def _instante(texto: str) -> datetime | None:
        try:
            return datetime.fromisoformat(str(texto).replace("Z", "+00:00"))
        except ValueError:
            return None

    @staticmethod
    def _vigencia(linha) -> int:
        v = int(linha["vigencia_dias"] or 0)
        base = v if v > 0 else VIGENCIA_PADRAO_DIAS.get(linha["categoria"], 180)
        return max(1, base // 2) if linha["tipo"] == "inferencia" and v <= 0 else base   # inferência vale metade

    @staticmethod
    def _assinatura(raiz: Path, arquivos: list[str]) -> dict:
        """Assina conteúdo com SHA-256, sem permitir que referências escapem da pasta do projeto."""
        saida = {}
        try:
            base = raiz.expanduser().resolve()
        except OSError:
            base = raiz.expanduser().absolute()
        for rel in arquivos[:30]:
            if "://" in rel or rel.startswith("memoria:"):
                continue
            try:
                alvo = (base / rel).resolve()
                alvo.relative_to(base)
                if not alvo.is_file():
                    saida[rel] = None
                    continue
                st = alvo.stat()
                digest = hashlib.sha256()
                with alvo.open("rb") as arquivo:
                    for bloco in iter(lambda: arquivo.read(1024 * 1024), b""):
                        digest.update(bloco)
                saida[rel] = {"size": st.st_size, "mtime_ns": st.st_mtime_ns,
                              "sha256": digest.hexdigest()}
            except (OSError, ValueError):
                # ValueError inclui caminho fora da raiz autorizada.
                saida[rel] = None
        return saida

    def _validade(self, linha, projeto: dict) -> tuple[str, str]:
        """vigente | vencida | arquivo_mudou | arquivo_ausente — com o motivo, para a interface mostrar."""
        ref = self._instante(linha["verificado_em"]) or self._instante(linha["atualizado_em"])
        if ref is not None:
            if ref.tzinfo is None:
                ref = ref.replace(tzinfo=timezone.utc)
            dias = (datetime.now(timezone.utc) - ref).days
            if dias > self._vigencia(linha):
                return "vencida", f"sem verificação há {dias} dias (vigência {self._vigencia(linha)})"
        try:
            gravados = json.loads(linha["hashes"] or "{}")
        except ValueError:
            gravados = {}
        if gravados and projeto.get("existe"):
            atuais = self._assinatura(Path(projeto["caminho"]), list(gravados))
            for rel, antes in gravados.items():
                agora = atuais.get(rel)
                if agora is None:
                    return "arquivo_ausente", f"{rel} não existe mais ou está fora da pasta do projeto"
                if isinstance(antes, dict):
                    if not isinstance(agora, dict) or antes.get("sha256") != agora.get("sha256"):
                        return "arquivo_mudou", f"{rel} mudou desde o registro (SHA-256 diferente)"
                elif isinstance(antes, list):
                    # Compatibilidade com memórias antigas que guardavam apenas tamanho e mtime.
                    if [agora.get("size"), agora.get("mtime_ns")] != list(antes):
                        return "arquivo_mudou", f"{rel} mudou desde o registro"
        return "vigente", ""

    def revalidar(self, id_: str) -> dict:
        """O humano (ou uma verificação) confirmou que a memória ainda vale: renova prazo e assinatura dos arquivos."""
        projeto = self.projeto()
        linha = self._carregar(str(id_))
        if not linha:
            raise ErroMemoria("memória não encontrada", 404)
        hashes = self._assinatura(Path(projeto["caminho"]), _ler_lista(linha["arquivos"])) if projeto["existe"] else {}
        self._exec("UPDATE memorias SET verificado_em=?, hashes=? WHERE id=? AND projeto=?",
                   (_agora(), json.dumps(hashes), id_, projeto["chave"]))
        return self.obter(id_, projeto) or {}

    def _carregar(self, id_: str) -> sqlite3.Row | None:
        linhas = self._exec("SELECT * FROM memorias WHERE id=? AND projeto=?", (id_, self.projeto()["chave"]), True)
        return linhas[0] if linhas else None

    def obter(self, id_: str, projeto: dict | None = None) -> dict | None:
        projeto = projeto or self.projeto()
        linha = self._carregar(str(id_))
        return self._item(linha, projeto) if linha else None

    # ---------- CRUD ----------

    def _normalizar(self, dados: dict, atual: dict | None = None) -> dict:
        base = dict(atual or {})
        if "categoria" in dados:
            base["categoria"] = str(dados.get("categoria") or "").strip()
        if "titulo" in dados:
            base["titulo"] = str(dados.get("titulo") or "").strip()
        if "conteudo" in dados:
            base["conteudo"] = str(dados.get("conteudo") or "").strip()
        if "tipo" in dados:
            base["tipo"] = str(dados.get("tipo") or "").strip()
        if "fonte" in dados:
            base["fonte"] = str(dados.get("fonte") or "").strip()[:500]
        if "arquivos" in dados:
            base["arquivos"] = _lista(dados.get("arquivos"))
        if "tags" in dados:
            base["tags"] = _lista(dados.get("tags"))
        if "relacoes" in dados:
            base["relacoes"] = _lista(dados.get("relacoes"))
        if "fixado" in dados:
            base["fixado"] = bool(dados.get("fixado"))
        if "vigencia_dias" in dados:
            try:
                base["vigencia_dias"] = max(0, min(3650, int(dados.get("vigencia_dias") or 0)))
            except (TypeError, ValueError):
                base["vigencia_dias"] = 0
        base["vigencia_dias"] = int(base.get("vigencia_dias") or 0)
        if not base.get("categoria") or base["categoria"] not in CATEGORIAS:
            base["categoria"] = "contexto"
        if not base.get("tipo") or base["tipo"] not in TIPOS:
            base["tipo"] = "fato"
        base["titulo"] = str(base.get("titulo") or "").strip()[:LIMITE_TITULO]
        base["conteudo"] = str(base.get("conteudo") or "").strip()[:LIMITE_CONTEUDO]
        base["fonte"] = str(base.get("fonte") or "").strip()[:500]
        base["arquivos"] = _lista(base.get("arquivos"))
        base["tags"] = _lista(base.get("tags"))
        base["relacoes"] = [r for r in _lista(base.get("relacoes")) if r]
        base["fixado"] = bool(base.get("fixado"))
        if not base["titulo"]:
            raise ErroMemoria("dê um título à memória")
        if not base["conteudo"]:
            raise ErroMemoria("a memória precisa de conteúdo")
        return base

    def criar(self, dados: dict) -> dict:
        projeto = self.projeto()
        d = self._normalizar(dados)
        agora = _agora()
        id_ = uuid.uuid4().hex[:12]
        self._exec(
            "INSERT INTO memorias (id,projeto,categoria,titulo,conteudo,tipo,fonte,arquivos,tags,relacoes,fixado,criado_em,"
            "atualizado_em,vigencia_dias,verificado_em,hashes) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (id_, projeto["chave"], d["categoria"], d["titulo"], d["conteudo"], d["tipo"], d["fonte"],
             json.dumps(d["arquivos"], ensure_ascii=False), json.dumps(d["tags"], ensure_ascii=False),
             json.dumps(d["relacoes"], ensure_ascii=False), int(d["fixado"]), agora, agora,
             d["vigencia_dias"], agora,
             json.dumps(self._assinatura(Path(projeto["caminho"]), d["arquivos"]) if projeto["existe"] else {})),
        )
        return self.obter(id_, projeto) or {}

    def _snapshot(self, linha: sqlite3.Row, acao: str) -> None:
        dados = {k: linha[k] for k in linha.keys()}
        self._exec("INSERT INTO memoria_historico (memoria_id,projeto,acao,dados,quando) VALUES (?,?,?,?,?)",
                   (linha["id"], linha["projeto"], acao, json.dumps(dados, ensure_ascii=False), _agora()))

    def atualizar(self, id_: str, dados: dict) -> dict:
        projeto = self.projeto()
        linha = self._carregar(str(id_))
        if not linha:
            raise ErroMemoria("memória não encontrada", 404)
        atual = self._item(linha, projeto)
        d = self._normalizar(dados, atual)
        self._snapshot(linha, "atualizar")
        self._exec(
            "UPDATE memorias SET categoria=?,titulo=?,conteudo=?,tipo=?,fonte=?,arquivos=?,tags=?,relacoes=?,fixado=?,"
            "atualizado_em=?,vigencia_dias=?,verificado_em=?,hashes=? WHERE id=? AND projeto=?",
            (d["categoria"], d["titulo"], d["conteudo"], d["tipo"], d["fonte"],
             json.dumps(d["arquivos"], ensure_ascii=False), json.dumps(d["tags"], ensure_ascii=False),
             json.dumps(d["relacoes"], ensure_ascii=False), int(d["fixado"]), _agora(), d["vigencia_dias"], _agora(),
             json.dumps(self._assinatura(Path(projeto["caminho"]), d["arquivos"]) if projeto["existe"] else {}),
             id_, projeto["chave"]),
        )
        return self.obter(id_, projeto) or {}

    def apagar(self, id_: str) -> bool:
        linha = self._carregar(str(id_))
        if not linha:
            return False
        projeto = self.projeto()["chave"]
        # Excluir é definitivo: o conteúdo também sai do histórico e das relações.
        self._exec("DELETE FROM memoria_historico WHERE memoria_id=? AND projeto=?", (id_, projeto))
        self._exec("DELETE FROM memorias WHERE id=? AND projeto=?", (id_, projeto))
        for outra in self._exec("SELECT id, relacoes FROM memorias WHERE projeto=? AND relacoes LIKE ?",
                                (projeto, f'%"{id_}"%'), True):
            restantes = [r for r in _ler_lista(outra["relacoes"]) if r != id_]
            self._exec("UPDATE memorias SET relacoes=? WHERE id=? AND projeto=?",
                       (json.dumps(restantes, ensure_ascii=False), outra["id"], projeto))
        return True

    def fixar(self, id_: str, fixado: bool) -> dict:
        linha = self._carregar(str(id_))
        if not linha:
            raise ErroMemoria("memória não encontrada", 404)
        self._exec("UPDATE memorias SET fixado=?, atualizado_em=? WHERE id=? AND projeto=?",
                   (int(bool(fixado)), _agora(), id_, self.projeto()["chave"]))
        return self.obter(id_) or {}

    def historico(self, id_: str) -> list[dict]:
        linhas = self._exec("SELECT * FROM memoria_historico WHERE memoria_id=? AND projeto=? ORDER BY id DESC LIMIT 30",
                            (str(id_), self.projeto()["chave"]), True)
        saida = []
        for ln in linhas:
            try:
                dados = json.loads(ln["dados"])
            except (TypeError, ValueError):
                dados = {}
            saida.append({"id": ln["id"], "acao": ln["acao"], "quando": ln["quando"], "dados": dados})
        return saida

    def restaurar(self, historico_id: int) -> dict:
        projeto = self.projeto()
        linhas = self._exec("SELECT * FROM memoria_historico WHERE id=? AND projeto=?", (int(historico_id), projeto["chave"]), True)
        if not linhas:
            raise ErroMemoria("versão não encontrada", 404)
        try:
            d = json.loads(linhas[0]["dados"])
        except (TypeError, ValueError):
            raise ErroMemoria("versão inválida", 400) from None
        atual = self._carregar(str(d.get("id", "")))
        if atual:
            self._snapshot(atual, "restaurar")
            self._exec(
                "UPDATE memorias SET categoria=?,titulo=?,conteudo=?,tipo=?,fonte=?,arquivos=?,tags=?,relacoes=?,fixado=?,"
                "atualizado_em=?,vigencia_dias=?,verificado_em=?,hashes=? WHERE id=? AND projeto=?",
                (d.get("categoria", "contexto"), d.get("titulo", "Sem título"), d.get("conteudo", ""),
                 d.get("tipo", "fato"), d.get("fonte", ""), d.get("arquivos", "[]"), d.get("tags", "[]"),
                 d.get("relacoes", "[]"), int(d.get("fixado", 0) or 0), _agora(),
                 int(d.get("vigencia_dias", 0) or 0), d.get("verificado_em", ""),
                 d.get("hashes", "{}"), d.get("id"), projeto["chave"]),
            )
        else:
            self._exec(
                "INSERT INTO memorias (id,projeto,categoria,titulo,conteudo,tipo,fonte,arquivos,tags,relacoes,fixado,"
                "criado_em,atualizado_em,vigencia_dias,verificado_em,hashes) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (d.get("id") or uuid.uuid4().hex[:12], projeto["chave"], d.get("categoria", "contexto"),
                 d.get("titulo", "Sem título"), d.get("conteudo", ""), d.get("tipo", "fato"), d.get("fonte", ""),
                 d.get("arquivos", "[]"), d.get("tags", "[]"), d.get("relacoes", "[]"),
                 int(d.get("fixado", 0) or 0), d.get("criado_em") or _agora(), _agora(),
                 int(d.get("vigencia_dias", 0) or 0), d.get("verificado_em", ""), d.get("hashes", "{}")),
            )
        return self.obter(str(d.get("id", ""))) or {}

    def limpar(self) -> int:
        """Esquece de verdade: apaga registros e histórico apenas do projeto ativo."""
        projeto = self.projeto()
        linhas = self._exec("SELECT COUNT(*) AS n FROM memorias WHERE projeto=?", (projeto["chave"],), True)
        total = int(linhas[0]["n"]) if linhas else 0
        self._exec("DELETE FROM memoria_historico WHERE projeto=?", (projeto["chave"],))
        self._exec("DELETE FROM memorias WHERE projeto=?", (projeto["chave"],))
        return total

    def exportar(self) -> dict:
        projeto = self.projeto()
        linhas = self._exec("SELECT * FROM memorias WHERE projeto=? ORDER BY fixado DESC, atualizado_em DESC",
                            (projeto["chave"],), True)
        itens = [self._item(ln, projeto) for ln in linhas]
        return {"projeto": projeto, "exportado_em": _agora(), "itens": itens}

    # ---------- busca e contexto ----------

    def _pontuar(self, item: dict, termos: list[str]) -> int:
        if not termos:
            return 1
        titulo = _sem_acento(item["titulo"])
        tags = " ".join(_sem_acento(t) for t in item["tags"])
        conteudo = _sem_acento(item["conteudo"])
        fonte = _sem_acento(item["fonte"])
        pontos = 0
        acertos = 0
        for termo in termos:
            if termo in titulo:
                pontos += 8
                acertos += 1
            if termo in tags:
                pontos += 5
                acertos += 1
            if termo in conteudo:
                pontos += 3
                acertos += 1
            if termo in fonte:
                pontos += 2
                acertos += 1
        if not acertos:
            return 0
        if item["fixado"]:
            pontos += 3
        if item["tipo"] == "fato":
            pontos += 1
        if item["tipo"] == "desatualizado":
            pontos -= 8
        if item["tipo"] == "inferencia":
            pontos -= 2
        if item.get("validade") == "arquivo_mudou":
            pontos -= 3
        return max(1, pontos)

    def listar(self, q: str = "", categoria: str = "", tipo: str = "", limite: int = 500) -> dict:
        projeto = self.projeto()
        linhas = self._exec("SELECT * FROM memorias WHERE projeto=? ORDER BY fixado DESC, atualizado_em DESC",
                            (projeto["chave"],), True)
        itens = [self._item(ln, projeto) for ln in linhas]
        termos = _termos(q)
        if categoria in CATEGORIAS:
            itens = [i for i in itens if i["categoria"] == categoria]
        if tipo in TIPOS:
            itens = [i for i in itens if i["tipo"] == tipo]
        if termos:
            pontuados = [(self._pontuar(i, termos), i) for i in itens]
            itens = [i for p, i in sorted(pontuados, key=lambda x: (-x[0], x[1]["atualizado_em"])) if p > 0]
        itens = itens[:max(1, min(int(limite or 500), 1000))]
        todos = [self._item(ln, projeto) for ln in linhas]
        resumo = {
            "total": len(todos),
            "fatos": sum(1 for i in todos if i["tipo"] == "fato"),
            "inferencias": sum(1 for i in todos if i["tipo"] == "inferencia"),
            "desatualizados": sum(1 for i in todos if i["tipo"] == "desatualizado"),
            "fixados": sum(1 for i in todos if i["fixado"]),
            "revisar": sum(1 for i in todos if i["precisa_revisao"]),
            "por_categoria": {k: sum(1 for i in todos if i["categoria"] == k) for k in CATEGORIAS},
        }
        return {"projeto": projeto, "itens": itens, "resumo": resumo, "categorias": CATEGORIAS, "tipos": TIPOS}

    def contexto(self, consulta: str = "", limite: int = 6) -> dict:
        """Seleciona apenas o que pode ajudar na tarefa atual. Nunca devolve a memória inteira."""
        projeto = self.projeto()
        linhas = self._exec("SELECT * FROM memorias WHERE projeto=? ORDER BY fixado DESC, atualizado_em DESC",
                            (projeto["chave"],), True)
        itens = [self._item(ln, projeto) for ln in linhas]
        termos = _termos(consulta)
        # Memória vencida ou cujo arquivo sumiu NÃO entra no prompt (a menos que a pessoa a tenha fixado);
        # se o arquivo só mudou, entra com um aviso para o agente conferir antes de confiar.
        candidatos = [i for i in itens if i["tipo"] != "desatualizado" and i["conteudo"]
                      and (i["fixado"] or i["validade"] in ("vigente", "arquivo_mudou"))]
        if termos:
            recentes = sorted(candidatos, key=lambda i: i["atualizado_em"], reverse=True)
            candidatos = [i for i in sorted(recentes, key=lambda i: (-self._pontuar(i, termos), not i["fixado"]))
                          if self._pontuar(i, termos) > 0]
        else:
            # Sem termos de busca (saudação, mensagem curta) só entram as memórias fixadas pelo usuário.
            # Nunca despejar o projeto inteiro no prompt por causa de um "oi".
            candidatos = [i for i in candidatos if i["fixado"]]
        escolhidos, partes, total = [], [], 0
        for item in candidatos:
            if len(escolhidos) >= max(1, min(int(limite or 6), 12)):
                break
            bloco = f"[{item['id']}] ({item['categoria_nome']} · {item['tipo_nome']}) {item['titulo']}: {item['conteudo']}"
            bloco += f" (fonte: {item['fonte'] or 'sem fonte registrada'}; verificada em {str(item['verificado_em'])[:10]})"
            if item["validade"] != "vigente":
                bloco += f" ⚠ {item['motivo_validade']} — confira antes de confiar"
            if total + len(bloco) > LIMITE_CONTEXTO:
                break
            escolhidos.append({"id": item["id"], "titulo": item["titulo"], "categoria": item["categoria"],
                               "categoria_nome": item["categoria_nome"], "tipo": item["tipo"],
                               "tipo_nome": item["tipo_nome"], "fonte": item["fonte"]})
            partes.append(bloco)
            total += len(bloco) + 2
        return {"projeto": projeto, "texto": "\n\n".join(partes), "usados": escolhidos}

    # ---------- análise real do projeto ----------

    def _upsert_analise(self, titulo: str, categoria: str, conteudo: str, fonte: str,
                        arquivos: list[str], tags: list[str]) -> str:
        projeto = self.projeto()
        linhas = self._exec("SELECT * FROM memorias WHERE projeto=? AND titulo=? AND fonte LIKE 'Análise automática%'",
                            (projeto["chave"], titulo), True)
        dados = {"categoria": categoria, "titulo": titulo, "conteudo": conteudo, "tipo": "fato",
                 "fonte": fonte, "arquivos": arquivos, "tags": tags}
        if linhas:
            atual = self._item(linhas[0], projeto)
            if atual["conteudo"] == conteudo and atual["arquivos"] == arquivos:
                return "mantida"
            self.atualizar(atual["id"], dados)
            return "atualizada"
        self.criar(dados)
        return "criada"

    def analisar_projeto(self) -> dict:
        projeto = self.projeto()
        raiz = Path(projeto["caminho"])
        if not raiz.is_dir():
            raise ErroMemoria("a pasta do projeto não existe: " + str(raiz), 404)
        if projeto.get("pessoal"):
            raise ErroMemoria("defina a pasta do projeto no Laboratório (ou em Ajustes) antes de analisar o Brain; "
                              "assim cada projeto tem a própria memória", 400)
        ignorar = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", ".next",
                   "target", "coverage", ".mypy_cache", ".pytest_cache"}
        contagem: dict[str, int] = {}
        total = 0
        pastas = []
        for atual, dirs, arquivos in os.walk(raiz):
            rel = Path(atual).relative_to(raiz)
            if rel == Path("."):
                pastas = sorted([d for d in dirs if d not in ignorar and not d.startswith(".")])[:12]
            dirs[:] = [d for d in dirs if d not in ignorar and not d.startswith(".")]
            for nome in arquivos:
                if total >= 4000:
                    break
                if nome.startswith("."):
                    continue
                ext = Path(nome).suffix.lower() or "(sem extensão)"
                contagem[ext] = contagem.get(ext, 0) + 1
                total += 1
            if total >= 4000:
                break
        if not total:
            raise ErroMemoria("não encontrei arquivos para analisar nesta pasta", 404)
        top = sorted(contagem.items(), key=lambda x: (-x[1], x[0]))[:8]
        resumo_arq = "\n".join(f"- {ext}: {n}" for ext, n in top)
        conteudo_arq = (f"Varredura real de {total} arquivos na raiz do projeto.\n\nTipos mais comuns:\n{resumo_arq}\n\n"
                        f"Pastas de primeiro nível: {', '.join(pastas) if pastas else 'nenhuma'}.")
        acoes = {"arquitetura": self._upsert_analise(
            "Arquitetura detectada", "arquitetura", conteudo_arq,
            "Análise automática · varredura de arquivos", [], ["arquitetura", "varredura"])}

        # README / LEIAME: documentação real, não texto inventado.
        for nome in ("LEIAME.md", "README.md", "README", "readme.md"):
            arq = raiz / nome
            if arq.is_file():
                try:
                    texto = arq.read_text(encoding="utf-8", errors="replace").strip()
                except OSError:
                    continue
                if texto:
                    acoes["contexto"] = self._upsert_analise(
                        "Visão geral documentada", "contexto", texto[:2400],
                        "Análise automática · " + nome, [nome], ["readme", "visão geral"])
                break

        # Manifestos: dependências e comandos reais.
        partes, fontes = [], []
        pkg = raiz / "package.json"
        if pkg.is_file():
            try:
                d = json.loads(pkg.read_text(encoding="utf-8", errors="replace"))
                scripts = d.get("scripts") or {}
                deps = list((d.get("dependencies") or {}).keys()) + list((d.get("devDependencies") or {}).keys())
                partes.append("package.json\nScripts: " + (", ".join(f"{k}={v}" for k, v in list(scripts.items())[:12]) or "nenhum")
                              + "\nDependências: " + (", ".join(deps[:18]) or "nenhuma"))
                fontes.append("package.json")
            except (OSError, ValueError, TypeError):
                pass
        for nome in ("requirements.txt", "pyproject.toml", "Pipfile"):
            arq = raiz / nome
            if arq.is_file():
                try:
                    linhas = [ln.strip() for ln in arq.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()]
                    partes.append(nome + "\n" + "\n".join(linhas[:20]))
                    fontes.append(nome)
                except OSError:
                    pass
                break
        if partes:
            acoes["dependencias"] = self._upsert_analise(
                "Dependências e comandos", "arquitetura", "\n\n".join(partes)[:3000],
                "Análise automática · " + ", ".join(fontes), fontes, ["dependências", "comandos"])

        # Testes: fato objetivo sobre a existência da pasta/arquivos.
        testes = [p for p in ("tests", "test", "__tests__", "spec") if (raiz / p).is_dir()]
        if testes:
            acoes["testes"] = self._upsert_analise(
                "Testes detectados", "arquitetura",
                "Pastas de teste encontradas: " + ", ".join(testes) + ". Antes de concluir uma tarefa, rode a suíte do projeto e registre o resultado real.",
                "Análise automática · estrutura de testes", testes, ["testes", "validação"])
        return {"projeto": projeto, "acoes": acoes, "arquivos": total}
