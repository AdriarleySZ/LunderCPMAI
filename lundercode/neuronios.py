"""Rede de neurônios de conhecimento do Brain — persistente, global e sem teto fixo.

Cada neurônio representa um conhecimento reutilizável (fato, habilidade, experimento, decisão...).
As conexões só existem com justificativa verificável (termos/tags em comum ou relação declarada).
A quantidade de neurônios é decidida pelo conteúdo: não há cota; a interface pagina e filtra.

Importante: isto é MEMÓRIA de conhecimento, não treinamento de modelo. Nenhum peso é alterado.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import threading
import time
import unicodedata
import uuid
from pathlib import Path

from .config import pasta_dados

CATEGORIAS = {
    "episodica": "Episódica (acontecimentos e conversas)",
    "semantica": "Semântica (conceitos e fatos)",
    "procedural": "Procedural (habilidades e métodos)",
    "projeto": "De projeto (decisões e progresso)",
    "preferencias": "Preferências (instruções duradouras)",
}

ESTADOS = {
    "pesquisado": "Pesquisado",
    "experimentado": "Experimentado",
    "validado": "Validado",
    "precisa_revisar": "Precisa revisar",
}

TIPOS_CONEXAO = {
    "depende_de": "Depende de",
    "e_um_tipo_de": "É um tipo de",
    "aplicado_em": "É aplicado em",
    "complementa": "Complementa",
    "contradiz": "Contradiz",
    "validado_por": "Foi validado por",
    "usado_no_projeto": "É usado no projeto",
    "relacionado": "Relacionado",
}

LIMITE_TITULO = 180
LIMITE_CONTEUDO = 24000
LIMITE_CONTEXTO = 7000
SIMILARIDADE_DEDUP = 0.78

_STOP = {
    "a", "o", "as", "os", "um", "uma", "de", "do", "da", "dos", "das", "em", "no", "na", "nos", "nas",
    "por", "para", "com", "sem", "que", "se", "e", "ou", "ao", "aos", "é", "são", "ser", "como",
    "mais", "menos", "muito", "pouco", "já", "não", "sim", "the", "of", "to", "and", "in", "on",
    "for", "with", "is", "are", "be", "this", "that", "it", "at", "by", "from", "uso", "usar",
}


def _agora() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime())


def _sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", str(texto or "")) if unicodedata.category(c) != "Mn").lower()


def _termos(texto: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9_]+", _sem_acento(texto))
            if (len(t) >= 3 or t.isdigit()) and t not in _STOP}


def _lista(valor, limite: int = 40) -> list[str]:
    if isinstance(valor, str):
        valor = [p.strip() for p in re.split(r"[\n;,]", valor)]
    if not isinstance(valor, (list, tuple)):
        return []
    saida: list[str] = []
    for item in valor:
        s = " ".join(str(item or "").split()).strip()
        if s and s not in saida:
            saida.append(s[:600])
        if len(saida) >= limite:
            break
    return saida


def _json_lista(valor) -> str:
    return json.dumps(_lista(valor), ensure_ascii=False)


def _ler_lista(valor) -> list[str]:
    try:
        return _lista(json.loads(valor or "[]"))
    except (TypeError, ValueError):
        return []


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def caminho_padrao() -> Path:
    return pasta_dados() / "neuronios.db"


class ErroNeuronio(Exception):
    def __init__(self, mensagem: str, codigo: int = 400):
        super().__init__(mensagem)
        self.codigo = codigo


class RedeNeuronios:
    """SQLite local. Sem embeddings e sem serviço externo: busca lexical determinística."""

    def __init__(self, cfg, caminho: Path | None = None):
        self.cfg = cfg
        arquivo = caminho or Path(str(cfg.get("neuronios_arquivo") or "").strip() or caminho_padrao())
        self.arquivo = Path(arquivo).expanduser()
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
                    CREATE TABLE IF NOT EXISTS neuronios (
                        id TEXT PRIMARY KEY,
                        projeto TEXT NOT NULL DEFAULT '',
                        titulo TEXT NOT NULL,
                        descricao TEXT NOT NULL DEFAULT '',
                        categoria TEXT NOT NULL DEFAULT 'semantica',
                        area TEXT NOT NULL DEFAULT '',
                        conteudo TEXT NOT NULL,
                        exemplos TEXT NOT NULL DEFAULT '[]',
                        procedimento TEXT NOT NULL DEFAULT '',
                        fontes TEXT NOT NULL DEFAULT '[]',
                        origem TEXT NOT NULL DEFAULT '',
                        confianca REAL NOT NULL DEFAULT 0.5,
                        estado TEXT NOT NULL DEFAULT 'pesquisado',
                        tags TEXT NOT NULL DEFAULT '[]',
                        limitacoes TEXT NOT NULL DEFAULT '',
                        hash TEXT NOT NULL DEFAULT '',
                        versao INTEGER NOT NULL DEFAULT 1,
                        usos INTEGER NOT NULL DEFAULT 0,
                        ajudou INTEGER NOT NULL DEFAULT 0,
                        atrapalhou INTEGER NOT NULL DEFAULT 0,
                        criado_em TEXT NOT NULL,
                        atualizado_em TEXT NOT NULL,
                        revisado_em TEXT NOT NULL DEFAULT ''
                    );
                    CREATE INDEX IF NOT EXISTS idx_neu_estado ON neuronios(estado);
                    CREATE INDEX IF NOT EXISTS idx_neu_cat ON neuronios(categoria);
                    CREATE INDEX IF NOT EXISTS idx_neu_hash ON neuronios(hash);
                    CREATE TABLE IF NOT EXISTS conexoes (
                        id TEXT PRIMARY KEY,
                        projeto TEXT NOT NULL DEFAULT '',
                        origem_id TEXT NOT NULL,
                        destino_id TEXT NOT NULL,
                        tipo TEXT NOT NULL DEFAULT 'relacionado',
                        intensidade REAL NOT NULL DEFAULT 0.5,
                        justificativa TEXT NOT NULL DEFAULT '',
                        evidencia TEXT NOT NULL DEFAULT '',
                        criado_em TEXT NOT NULL,
                        UNIQUE(origem_id, destino_id, tipo)
                    );
                    CREATE INDEX IF NOT EXISTS idx_con_origem ON conexoes(origem_id);
                    CREATE INDEX IF NOT EXISTS idx_con_destino ON conexoes(destino_id);
                    CREATE TABLE IF NOT EXISTS historico (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        neuronio_id TEXT NOT NULL,
                        projeto TEXT NOT NULL DEFAULT '',
                        acao TEXT NOT NULL,
                        dados TEXT NOT NULL,
                        quando TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_his_neu ON historico(neuronio_id);
                    """
                )
                con.commit()
            finally:
                con.close()

    def _exec(self, sql: str, params=(), fetch: bool = False):
        with self._trava:
            con = self._conectar()
            try:
                cur = con.execute(sql, params)
                con.commit()
                return cur.fetchall() if fetch else cur
            finally:
                con.close()

    # ---------- normalização e isolamento por projeto ----------

    def _projeto_atual(self) -> str:
        bruto = str(self.cfg.get("lab_pasta") or "").strip() or str(self.cfg.get("pasta_trabalho") or "").strip()
        if not bruto:
            return ""
        try:
            return os.path.normcase(str(Path(bruto).expanduser().resolve()))[:500]
        except OSError:
            return os.path.normcase(str(Path(bruto).expanduser().absolute()))[:500]

    def _projetos_visiveis(self) -> tuple[str, ...]:
        atual = self._projeto_atual()
        return ("", atual) if atual else ("",)

    def _visivel(self, linha) -> bool:
        return bool(linha is not None and linha["projeto"] in self._projetos_visiveis())

    def _normalizar(self, dados: dict, atual: dict | None = None) -> dict:
        base = dict(atual or {})
        for chave, padrao in (("titulo", ""), ("descricao", ""), ("categoria", "semantica"),
                              ("area", ""), ("conteudo", ""), ("procedimento", ""),
                              ("origem", ""), ("estado", "pesquisado"), ("limitacoes", "")):
            base.setdefault(chave, padrao)
        for chave in ("exemplos", "fontes", "tags"):
            base.setdefault(chave, [])
        base.setdefault("confianca", 0.5)
        for chave in ("titulo", "descricao", "categoria", "area", "conteudo", "procedimento",
                      "origem", "estado", "limitacoes"):
            if chave in dados:
                base[chave] = str(dados.get(chave) or "").strip()
        for chave in ("exemplos", "fontes", "tags"):
            if chave in dados:
                base[chave] = _lista(dados.get(chave))
        if "confianca" in dados:
            try:
                base["confianca"] = max(0.0, min(1.0, float(dados.get("confianca"))))
            except (TypeError, ValueError):
                base["confianca"] = 0.5
        base["titulo"] = str(base.get("titulo") or "").strip()[:LIMITE_TITULO]
        base["conteudo"] = str(base.get("conteudo") or "").strip()[:LIMITE_CONTEUDO]
        base["categoria"] = base.get("categoria") if base.get("categoria") in CATEGORIAS else "semantica"
        base["estado"] = base.get("estado") if base.get("estado") in ESTADOS else "pesquisado"
        base["confianca"] = float(base.get("confianca", 0.5) if base.get("confianca") is not None else 0.5)
        base["exemplos"] = _lista(base.get("exemplos"))
        base["fontes"] = _lista(base.get("fontes"))
        base["tags"] = _lista(base.get("tags"))
        if not base["titulo"]:
            raise ErroNeuronio("dê um título ao neurônio")
        if not base["conteudo"]:
            raise ErroNeuronio("o neurônio precisa de conteúdo")
        return base

    @staticmethod
    def _hash(titulo: str, conteudo: str) -> str:
        import hashlib
        return hashlib.sha1((_sem_acento(titulo) + "\n" + _sem_acento(conteudo)).encode("utf-8")).hexdigest()

    def _item(self, linha: sqlite3.Row) -> dict:
        return {
            "id": linha["id"], "projeto": linha["projeto"], "titulo": linha["titulo"],
            "descricao": linha["descricao"], "categoria": linha["categoria"],
            "categoria_nome": CATEGORIAS.get(linha["categoria"], linha["categoria"]),
            "area": linha["area"], "conteudo": linha["conteudo"],
            "exemplos": _ler_lista(linha["exemplos"]), "procedimento": linha["procedimento"],
            "fontes": _ler_lista(linha["fontes"]), "origem": linha["origem"],
            "confianca": round(float(linha["confianca"] or 0), 2), "estado": linha["estado"],
            "estado_nome": ESTADOS.get(linha["estado"], linha["estado"]),
            "tags": _ler_lista(linha["tags"]), "limitacoes": linha["limitacoes"],
            "versao": int(linha["versao"] or 1), "usos": int(linha["usos"] or 0),
            "ajudou": int(linha["ajudou"] or 0), "atrapalhou": int(linha["atrapalhou"] or 0),
            "criado_em": linha["criado_em"], "atualizado_em": linha["atualizado_em"],
            "revisado_em": linha["revisado_em"],
        }

    # ---------- CRUD ----------

    def _carregar(self, id_: str) -> sqlite3.Row | None:
        linhas = self._exec("SELECT * FROM neuronios WHERE id=?", (str(id_),), True)
        return linhas[0] if linhas else None

    def obter(self, id_: str) -> dict | None:
        linha = self._carregar(id_)
        if not self._visivel(linha):
            return None
        item = self._item(linha)
        item["conexoes"] = self.conexoes_de(id_)
        item["historico"] = self.historico(id_)
        return item

    def _parecido(self, d: dict, projeto: str) -> sqlite3.Row | None:
        """Deduplica apenas dentro do mesmo projeto; um projeto não altera a memória de outro."""
        h = self._hash(d["titulo"], d["conteudo"])
        linhas = self._exec("SELECT * FROM neuronios WHERE hash=? AND projeto=? LIMIT 1", (h, projeto), True)
        if linhas:
            return linhas[0]
        termos = _termos(d["titulo"] + " " + " ".join(d["tags"]))
        candidatos = self._exec("SELECT * FROM neuronios WHERE projeto=? ORDER BY atualizado_em DESC LIMIT 800",
                                (projeto,), True)
        melhor, nota, comuns = None, 0.0, 0
        for ln in candidatos:
            outros = _termos(ln["titulo"] + " " + " ".join(_ler_lista(ln["tags"])))
            j = _jaccard(termos, outros)
            if j > nota:
                melhor, nota, comuns = ln, j, len(termos & outros)
        if melhor is None:
            return None
        # Título idêntico (sem acento) ou similaridade alta COM pelo menos 2 termos em comum.
        # Só uma palavra genérica em comum ("receita", "conhecimento") não é conhecimento equivalente.
        mesmo_titulo = " ".join(_sem_acento(melhor["titulo"]).split()) == " ".join(_sem_acento(d["titulo"]).split())
        return melhor if mesmo_titulo or (nota >= SIMILARIDADE_DEDUP and comuns >= 2) else None

    def criar(self, dados: dict) -> dict:
        d = self._normalizar(dados)
        projeto = str(dados.get("projeto") or self._projeto_atual()).strip()[:500]
        if projeto not in self._projetos_visiveis():
            raise ErroNeuronio("o neurônio só pode ser criado no projeto ativo ou no espaço global")
        parecido = self._parecido(d, projeto)
        if parecido:
            # Conhecimento equivalente: atualiza em vez de duplicar (e registra a decisão).
            merged = {
                "descricao": d["descricao"] or parecido["descricao"],
                "conteudo": (parecido["conteudo"] + "\n\n" + d["conteudo"])[:LIMITE_CONTEUDO]
                if d["conteudo"] not in parecido["conteudo"] else parecido["conteudo"],
                "exemplos": _ler_lista(parecido["exemplos"]) + d["exemplos"],
                "fontes": _ler_lista(parecido["fontes"]) + d["fontes"],
                "tags": _ler_lista(parecido["tags"]) + d["tags"],
                "confianca": max(float(parecido["confianca"] or 0), d["confianca"]),
                "estado": self._melhor_estado(parecido["estado"], d["estado"]),
                "area": d["area"] or parecido["area"],
                "origem": parecido["origem"] or d["origem"],
                "limitacoes": d["limitacoes"] or parecido["limitacoes"],
            }
            item = self.atualizar(parecido["id"], merged, motivo="conhecimento equivalente (deduplicação)")
            item["acao"] = "atualizada"
            return item
        agora = _agora()
        id_ = uuid.uuid4().hex[:12]
        self._exec(
            "INSERT INTO neuronios (id,projeto,titulo,descricao,categoria,area,conteudo,exemplos,procedimento,"
            "fontes,origem,confianca,estado,tags,limitacoes,hash,versao,criado_em,atualizado_em,revisado_em) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (id_, projeto, d["titulo"], d["descricao"], d["categoria"], d["area"], d["conteudo"],
             _json_lista(d["exemplos"]), d["procedimento"], _json_lista(d["fontes"]), d["origem"],
             d["confianca"], d["estado"], _json_lista(d["tags"]), d["limitacoes"],
             self._hash(d["titulo"], d["conteudo"]), 1, agora, agora,
             agora if d["estado"] == "validado" else ""),
        )
        self._snapshot(id_, "criar", {"titulo": d["titulo"], "estado": d["estado"]})
        item = self.obter(id_) or {}
        item["acao"] = "criada"
        return item

    @staticmethod
    def _melhor_estado(a: str, b: str) -> str:
        ordem = {"precisa_revisar": 0, "pesquisado": 1, "experimentado": 2, "validado": 3}
        return a if ordem.get(a, 1) >= ordem.get(b, 1) else b

    def _snapshot(self, id_: str, acao: str, dados: dict) -> None:
        linha = self._carregar(id_)
        if not linha:
            return
        self._exec("INSERT INTO historico (neuronio_id,projeto,acao,dados,quando) VALUES (?,?,?,?,?)",
                   (id_, linha["projeto"], acao, json.dumps(dados, ensure_ascii=False), _agora()))

    def atualizar(self, id_: str, dados: dict, motivo: str = "") -> dict:
        linha = self._carregar(id_)
        if not self._visivel(linha):
            raise ErroNeuronio("neurônio não encontrado neste projeto", 404)
        atual = self._item(linha)
        d = self._normalizar(dados, atual)
        self._snapshot(id_, "atualizar", {"motivo": motivo, "antes": {"titulo": atual["titulo"],
                                                                     "estado": atual["estado"],
                                                                     "confianca": atual["confianca"]}})
        self._exec(
            "UPDATE neuronios SET titulo=?,descricao=?,categoria=?,area=?,conteudo=?,exemplos=?,procedimento=?,"
            "fontes=?,origem=?,confianca=?,estado=?,tags=?,limitacoes=?,hash=?,versao=versao+1,atualizado_em=?,"
            "revisado_em=? WHERE id=?",
            (d["titulo"], d["descricao"], d["categoria"], d["area"], d["conteudo"], _json_lista(d["exemplos"]),
             d["procedimento"], _json_lista(d["fontes"]), d["origem"], d["confianca"], d["estado"],
             _json_lista(d["tags"]), d["limitacoes"], self._hash(d["titulo"], d["conteudo"]), _agora(),
             _agora() if d["estado"] == "validado" else linha["revisado_em"], id_),
        )
        return self.obter(id_) or {}

    def apagar(self, id_: str) -> bool:
        if not self._visivel(self._carregar(id_)):
            return False
        self._exec("DELETE FROM conexoes WHERE origem_id=? OR destino_id=?", (id_, id_))
        self._exec("DELETE FROM historico WHERE neuronio_id=?", (id_,))
        self._exec("DELETE FROM neuronios WHERE id=?", (id_,))
        return True

    def historico(self, id_: str) -> list[dict]:
        if not self._visivel(self._carregar(id_)):
            return []
        linhas = self._exec("SELECT * FROM historico WHERE neuronio_id=? ORDER BY id DESC LIMIT 40", (id_,), True)
        saida = []
        for ln in linhas:
            try:
                dados = json.loads(ln["dados"])
            except (TypeError, ValueError):
                dados = {}
            saida.append({"id": ln["id"], "acao": ln["acao"], "quando": ln["quando"], "dados": dados})
        return saida

    # ---------- conexões ----------

    def conectar(self, origem: str, destino: str, tipo: str = "relacionado", intensidade: float = 0.5,
                 justificativa: str = "", evidencia: str = "") -> dict:
        if origem == destino:
            raise ErroNeuronio("um neurônio não pode se conectar a si mesmo")
        a, b = self._carregar(origem), self._carregar(destino)
        if not self._visivel(a) or not self._visivel(b):
            raise ErroNeuronio("neurônio de origem ou destino não existe neste projeto", 404)
        if a["projeto"] != b["projeto"]:
            raise ErroNeuronio("não é permitido conectar conhecimentos de projetos diferentes")
        justificativa = " ".join(str(justificativa or "").split())[:600]
        if not justificativa:
            raise ErroNeuronio("toda conexão precisa de justificativa verificável")
        tipo = tipo if tipo in TIPOS_CONEXAO else "relacionado"
        try:
            intensidade = max(0.0, min(1.0, float(intensidade)))
        except (TypeError, ValueError):
            intensidade = 0.5
        existente = self._exec("SELECT * FROM conexoes WHERE origem_id=? AND destino_id=? AND tipo=?",
                               (origem, destino, tipo), True)
        if existente:
            self._exec("UPDATE conexoes SET intensidade=?,justificativa=?,evidencia=? WHERE id=?",
                       (intensidade, justificativa, str(evidencia or "")[:800], existente[0]["id"]))
            cid = existente[0]["id"]
        else:
            cid = uuid.uuid4().hex[:12]
            self._exec("INSERT INTO conexoes (id,projeto,origem_id,destino_id,tipo,intensidade,justificativa,"
                       "evidencia,criado_em) VALUES (?,?,?,?,?,?,?,?,?)",
                       (cid, a["projeto"], origem, destino, tipo, intensidade, justificativa,
                        str(evidencia or "")[:800], _agora()))
        return {"id": cid, "origem_id": origem, "destino_id": destino, "tipo": tipo,
                "tipo_nome": TIPOS_CONEXAO.get(tipo, tipo), "intensidade": intensidade,
                "justificativa": justificativa, "evidencia": str(evidencia or "")[:800]}

    def conexoes_de(self, id_: str) -> list[dict]:
        no = self._carregar(id_)
        if not self._visivel(no):
            return []
        linhas = self._exec(
            "SELECT c.*, o.titulo AS origem_titulo, d.titulo AS destino_titulo FROM conexoes c "
            "JOIN neuronios o ON o.id=c.origem_id JOIN neuronios d ON d.id=c.destino_id "
            "WHERE c.projeto=? AND (c.origem_id=? OR c.destino_id=?) "
            "ORDER BY c.intensidade DESC LIMIT 200",
            (no["projeto"], id_, id_), True)
        return [{"id": ln["id"], "origem_id": ln["origem_id"], "destino_id": ln["destino_id"],
                 "origem_titulo": ln["origem_titulo"], "destino_titulo": ln["destino_titulo"],
                 "tipo": ln["tipo"], "tipo_nome": TIPOS_CONEXAO.get(ln["tipo"], ln["tipo"]),
                 "intensidade": round(float(ln["intensidade"] or 0), 2),
                 "justificativa": ln["justificativa"], "evidencia": ln["evidencia"],
                 "criado_em": ln["criado_em"]} for ln in linhas]

    def apagar_conexao(self, id_: str) -> bool:
        linhas = self._exec("SELECT projeto FROM conexoes WHERE id=?", (str(id_),), True)
        if not linhas or linhas[0]["projeto"] not in self._projetos_visiveis():
            return False
        return self._exec("DELETE FROM conexoes WHERE id=?", (str(id_),)).rowcount > 0

    def consolidar(self, principal: str, secundario: str, titulo: str = "") -> dict:
        """Junta dois conhecimentos equivalentes sem apagar a origem (mantém rastreabilidade)."""
        a, b = self._carregar(principal), self._carregar(secundario)
        if not self._visivel(a) or not self._visivel(b):
            raise ErroNeuronio("neurônio não encontrado neste projeto", 404)
        if a["projeto"] != b["projeto"]:
            raise ErroNeuronio("não é possível consolidar conhecimentos de projetos diferentes")
        ia, ib = self._item(a), self._item(b)
        conteudo = ia["conteudo"] if ib["conteudo"] in ia["conteudo"] else (ia["conteudo"] + "\n\n" + ib["conteudo"])
        item = self.atualizar(principal, {
            "titulo": titulo or ia["titulo"],
            "descricao": ia["descricao"] or ib["descricao"],
            "conteudo": conteudo,
            "exemplos": ia["exemplos"] + ib["exemplos"],
            "fontes": ia["fontes"] + ib["fontes"],
            "tags": ia["tags"] + ib["tags"],
            "confianca": max(ia["confianca"], ib["confianca"]),
            "estado": self._melhor_estado(ia["estado"], ib["estado"]),
            "limitacoes": ia["limitacoes"] or ib["limitacoes"],
        }, motivo="consolidação com o neurônio " + secundario)
        self.conectar(principal, secundario, "complementa", 0.8,
                      f"consolidado em «{item['titulo']}» (versão {item['versao']})",
                      "conteúdo, fontes e tags reunidos")
        self.atualizar(secundario, {"estado": "precisa_revisar",
                                    "limitacoes": "consolidado em " + principal + "; revise antes de reutilizar"},
                       motivo="consolidado em " + principal)
        return item

    def dividir(self, id_: str, titulos: list[str] | None = None) -> list[dict]:
        """Divide um neurônio grande em dois, preservando o original como histórico."""
        linha = self._carregar(id_)
        if not self._visivel(linha):
            raise ErroNeuronio("neurônio não encontrado neste projeto", 404)
        item = self._item(linha)
        partes = [p.strip() for p in re.split(r"\n\s*\n", item["conteudo"]) if p.strip()]
        if len(partes) < 2:
            raise ErroNeuronio("o conteúdo é curto demais para dividir (use dois parágrafos ou mais)")
        meio = max(1, len(partes) // 2)
        blocos = ["\n\n".join(partes[:meio]), "\n\n".join(partes[meio:])]
        nomes = _lista(titulos, 2) or [item["titulo"] + " (parte 1)", item["titulo"] + " (parte 2)"]
        novos = []
        for i, bloco in enumerate(blocos):
            novos.append(self.criar({
                "titulo": nomes[i] if i < len(nomes) else f"{item['titulo']} (parte {i + 1})",
                "projeto": item["projeto"],
                "descricao": item["descricao"], "categoria": item["categoria"], "area": item["area"],
                "conteudo": bloco, "exemplos": item["exemplos"], "procedimento": item["procedimento"],
                "fontes": item["fontes"], "origem": f"divisão de {id_}", "confianca": item["confianca"],
                "estado": "pesquisado", "tags": item["tags"],
                "limitacoes": "parte de um conhecimento maior; confira o original " + id_,
            }))
        for novo in novos:
            self.conectar(novo["id"], id_, "complementa", 0.7,
                          f"parte extraída do neurônio «{item['titulo']}»", "divisão registrada no histórico")
        self.atualizar(id_, {"estado": "precisa_revisar",
                             "limitacoes": "dividido em " + ", ".join(n["id"] for n in novos)},
                       motivo="divisão em " + ", ".join(n["id"] for n in novos))
        return novos

    # ---------- ingestão com deduplicação e conexões justificadas ----------

    def ingerir(self, conhecimento: dict) -> dict:
        """Cria/atualiza um neurônio e liga aos conhecimentos relacionados (com justificativa)."""
        item = self.criar(conhecimento)
        conexoes = []
        if item.get("acao") == "criada":
            novos_termos = _termos(item["titulo"] + " " + " ".join(item["tags"]))
            candidatos = self._exec("SELECT * FROM neuronios WHERE id!=? AND projeto=? "
                                    "ORDER BY atualizado_em DESC LIMIT 300",
                                    (item["id"], item["projeto"]), True)
            for ln in candidatos:
                outros = _termos(ln["titulo"] + " " + " ".join(_ler_lista(ln["tags"])))
                comuns = sorted(novos_termos & outros)
                if len(comuns) >= 2:
                    conexoes.append(self.conectar(
                        item["id"], ln["id"], "relacionado",
                        min(0.9, 0.3 + 0.1 * len(comuns)),
                        "termos em comum: " + ", ".join(comuns[:8]),
                        "similaridade lexical entre título/tags"))
                if len(conexoes) >= 8:
                    break
        for rel in conhecimento.get("relacoes") or []:
            if not isinstance(rel, dict):
                continue
            destino = str(rel.get("destino_id") or rel.get("destino") or "").strip()
            no_destino = self._carregar(destino) if destino else None
            if no_destino and self._visivel(no_destino) and no_destino["projeto"] == item["projeto"]:
                conexoes.append(self.conectar(
                    item["id"], destino, str(rel.get("tipo") or "relacionado"),
                    float(rel.get("intensidade") or 0.5),
                    str(rel.get("justificativa") or "relação declarada na origem do conhecimento"),
                    str(rel.get("evidencia") or "")))
        item["conexoes_criadas"] = conexoes
        return item

    # ---------- busca, contexto e painel ----------

    def _pontuar(self, item: dict, termos: set[str]) -> int:
        if not termos:
            return 1
        titulo = _sem_acento(item["titulo"])
        tags = _sem_acento(" ".join(item["tags"]))
        conteudo = _sem_acento(item["conteudo"])
        area = _sem_acento(item["area"] + " " + item["descricao"])
        pontos = 0
        for termo in termos:
            if termo in titulo:
                pontos += 8
            if termo in tags:
                pontos += 5
            if termo in area:
                pontos += 3
            if termo in conteudo:
                pontos += 2
        if pontos == 0:
            return 0
        pontos += int(round(item["confianca"] * 4))
        if item["estado"] == "validado":
            pontos += 4
        elif item["estado"] == "experimentado":
            pontos += 2
        elif item["estado"] == "precisa_revisar":
            pontos -= 6
        if item["usos"]:
            pontos += min(4, item["usos"] // 5)
        return max(1, pontos)

    def listar(self, q: str = "", categoria: str = "", estado: str = "", area: str = "",
               limite: int = 120, offset: int = 0) -> dict:
        projetos = self._projetos_visiveis()
        placeholders = ",".join("?" for _ in projetos)
        linhas = self._exec(f"SELECT * FROM neuronios WHERE projeto IN ({placeholders}) "
                            "ORDER BY atualizado_em DESC", projetos, True)
        itens = [self._item(ln) for ln in linhas]
        total = len(itens)
        if categoria in CATEGORIAS:
            itens = [i for i in itens if i["categoria"] == categoria]
        if estado in ESTADOS:
            itens = [i for i in itens if i["estado"] == estado]
        if area:
            itens = [i for i in itens if _sem_acento(area) in _sem_acento(i["area"])]
        termos = _termos(q)
        if termos:
            itens = sorted((i for i in itens if self._pontuar(i, termos) > 0),
                           key=lambda i: (-self._pontuar(i, termos), i["atualizado_em"]))
        limite = max(1, min(int(limite or 120), 500))
        offset = max(0, int(offset or 0))
        pagina = itens[offset:offset + limite]
        return {"itens": pagina, "total": len(itens), "total_geral": total,
                "offset": offset, "limite": limite, "categorias": CATEGORIAS, "estados": ESTADOS,
                "tipos_conexao": TIPOS_CONEXAO, "resumo": self.resumo()}

    def resumo(self) -> dict:
        projetos = self._projetos_visiveis()
        placeholders = ",".join("?" for _ in projetos)
        linhas = self._exec(f"SELECT categoria, estado, confianca FROM neuronios "
                            f"WHERE projeto IN ({placeholders})", projetos, True)
        total = len(linhas)
        conexoes = self._exec(f"SELECT COUNT(*) AS n FROM conexoes WHERE projeto IN ({placeholders})",
                              projetos, True)
        return {
            "total": total,
            "conexoes": int(conexoes[0]["n"]),
            "por_categoria": {k: sum(1 for ln in linhas if ln["categoria"] == k) for k in CATEGORIAS},
            "por_estado": {k: sum(1 for ln in linhas if ln["estado"] == k) for k in ESTADOS},
            "confianca_media": round(sum(float(ln["confianca"] or 0) for ln in linhas) / total, 2) if total else 0.0,
            "precisa_revisar": sum(1 for ln in linhas if ln["estado"] == "precisa_revisar"),
            "baixa_confianca": sum(1 for ln in linhas if float(ln["confianca"] or 0) < 0.4),
        }

    def contexto(self, consulta: str, limite: int = 8, profundidade: int = 1,
                 incluir_pesquisados: bool = True) -> dict:
        """Recupera conhecimento do projeto ativo e vizinhos por BFS.

        Por padrão, só usa conhecimento experimentado/validado. Estudos podem pedir
        explicitamente itens apenas pesquisados para decidir o que ainda precisa ser verificado.
        """
        consulta = " ".join(str(consulta or "").split())[:600]
        termos = _termos(consulta)
        projetos = self._projetos_visiveis()
        placeholders = ",".join("?" for _ in projetos)
        linhas = self._exec(
            f"SELECT * FROM neuronios WHERE projeto IN ({placeholders}) "
            "ORDER BY atualizado_em DESC LIMIT 1500", projetos, True)
        estados_permitidos = {"validado", "experimentado"}
        if incluir_pesquisados:
            estados_permitidos.add("pesquisado")
        itens = [self._item(ln) for ln in linhas if ln["estado"] in estados_permitidos]
        pontuados = sorted(
            ((self._pontuar(i, termos), i) for i in itens if self._pontuar(i, termos) > 0),
            key=lambda x: (-x[0], x[1]["atualizado_em"]))
        if not termos:
            pontuados = [(1, i) for i in itens][:max(1, min(int(limite or 8), 20))]
        escolhidos = [i for _, i in pontuados[:max(1, min(int(limite or 8), 20))]]
        ids = {i["id"] for i in escolhidos}
        relacionados: list[tuple[dict, dict]] = []
        fronteira = list(escolhidos)
        profundidade = max(0, min(int(profundidade or 0), 4))
        for _ in range(profundidade):
            proxima = []
            for item in fronteira:
                for c in self.conexoes_de(item["id"]):
                    outro = c["destino_id"] if c["origem_id"] == item["id"] else c["origem_id"]
                    if outro in ids or len(relacionados) >= 12:
                        continue
                    ln = self._carregar(outro)
                    if not ln or ln["estado"] not in estados_permitidos or ln["projeto"] != item["projeto"]:
                        continue
                    relacionado = self._item(ln)
                    ids.add(outro)
                    relacionados.append((relacionado, c))
                    proxima.append(relacionado)
                    if len(relacionados) >= 12:
                        break
                if len(relacionados) >= 12:
                    break
            fronteira = proxima
            if not fronteira or len(relacionados) >= 12:
                break
        partes, total, usados = [], 0, []
        for item in escolhidos + [r[0] for r in relacionados]:
            bloco = (f"[{item['id']}] ({item['categoria_nome']} · {item['estado_nome']} · confiança "
                     f"{int(item['confianca'] * 100)}%) {item['titulo']}: {item['conteudo'][:900]}")
            if item["limitacoes"]:
                bloco += f" Limitações: {item['limitacoes'][:300]}"
            if item["fontes"]:
                bloco += " Fontes: " + "; ".join(item["fontes"][:4])
            if total + len(bloco) > LIMITE_CONTEXTO:
                break
            partes.append(bloco)
            usados.append({"id": item["id"], "titulo": item["titulo"], "estado": item["estado"],
                           "confianca": item["confianca"], "categoria": item["categoria"],
                           "projeto": item["projeto"]})
            total += len(bloco) + 2
        texto = ""
        if partes:
            texto = ("REDE DE CONHECIMENTO DO BRAIN (memória, não treinamento; confira fontes e limitações):\n"
                     + "\n\n".join(partes))
        return {"texto": texto, "usados": usados, "relacionados": [
            {"id": i["id"], "titulo": i["titulo"], "conexao": c["tipo_nome"],
             "justificativa": c["justificativa"]} for i, c in relacionados]}

    def registrar_uso(self, id_: str, sucesso: bool) -> None:
        linha = self._carregar(id_)
        if not self._visivel(linha):
            return
        self._exec("UPDATE neuronios SET usos=usos+1, ajudou=ajudou+?, atrapalhou=atrapalhou+? WHERE id=?",
                   (1 if sucesso else 0, 0 if sucesso else 1, str(id_)))
        if not sucesso:
            linha = self._carregar(id_)
            if linha and int(linha["atrapalhou"] or 0) >= 3 and int(linha["ajudou"] or 0) == 0:
                self.atualizar(id_, {"estado": "precisa_revisar",
                                     "limitacoes": "falhou em 3 usos seguidos; revise antes de reutilizar"},
                               motivo="avaliação automática de uso")

    def exportar(self) -> dict:
        projetos = self._projetos_visiveis()
        placeholders = ",".join("?" for _ in projetos)
        linhas = self._exec(f"SELECT * FROM neuronios WHERE projeto IN ({placeholders}) ORDER BY criado_em",
                            projetos, True)
        conexoes = self._exec(f"SELECT * FROM conexoes WHERE projeto IN ({placeholders}) ORDER BY criado_em",
                              projetos, True)
        return {"exportado_em": _agora(), "neuronios": [self._item(ln) for ln in linhas],
                "conexoes": [dict(ln) for ln in conexoes]}
