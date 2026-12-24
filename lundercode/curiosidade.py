"""Motor de curiosidade: propõe estudos úteis sem esperar uma ordem, com limites e prioridade.

Não é consciência nem desejo: é uma fila de perguntas operacionais com custo, benefício, risco,
urgência e justificativa. Toda proposta nasce de um fato observável (erro repetido, conhecimento
desatualizado, tarefa travada, ideia registrada no Brain) — nada é inventado pela interface.
"""

from __future__ import annotations

import json
import re
import sqlite3
import threading
import time
import unicodedata
import uuid
from pathlib import Path

from .config import pasta_dados

ORIGENS = {
    "erro": "Erro repetido em projeto",
    "brain": "Lacuna ou conflito no Brain",
    "projeto": "Tarefa travada ou repetitiva",
    "tecnologia": "Tecnologia ligada ao trabalho atual",
    "ideia": "Ideia registrada pelo usuário",
    "tendencia": "Fonte técnica atual",
    "manual": "Pedido direto",
}

ESTADOS = {
    "proposta": "Proposta",
    "aprovada": "Aprovada",
    "em_estudo": "Em estudo",
    "concluida": "Concluída",
    "descartada": "Descartada",
    "pausada": "Pausada",
}

_STOP = {"a", "o", "as", "os", "um", "uma", "de", "do", "da", "em", "no", "na", "por", "para",
         "com", "que", "se", "e", "ou", "como", "mais", "não", "sim", "the", "of", "to", "and"}


def _agora() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime())


def _sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", str(texto or "")) if unicodedata.category(c) != "Mn").lower()


def _chave(texto: str) -> str:
    return re.sub(r"\s+", " ", _sem_acento(texto)).strip()[:240]


def _num(valor, padrao: float = 3.0) -> float:
    try:
        return max(1.0, min(5.0, float(valor)))
    except (TypeError, ValueError):
        return padrao


class ErroCuriosidade(Exception):
    def __init__(self, mensagem: str, codigo: int = 400):
        super().__init__(mensagem)
        self.codigo = codigo


class MotorCuriosidade:
    def __init__(self, cfg, caminho: Path | None = None):
        self.cfg = cfg
        arquivo = caminho or Path(str(cfg.get("curiosidade_arquivo") or "").strip()
                                  or (pasta_dados() / "curiosidade.db"))
        self.arquivo = Path(arquivo).expanduser()
        self.arquivo.parent.mkdir(parents=True, exist_ok=True)
        self._trava = threading.Lock()
        self._criar()

    def _conectar(self) -> sqlite3.Connection:
        con = sqlite3.connect(str(self.arquivo), timeout=10)
        con.row_factory = sqlite3.Row
        return con

    def _criar(self) -> None:
        with self._trava:
            con = self._conectar()
            try:
                con.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS oportunidades (
                        id TEXT PRIMARY KEY,
                        projeto TEXT NOT NULL DEFAULT '',
                        pergunta TEXT NOT NULL,
                        hipotese TEXT NOT NULL DEFAULT '',
                        relevancia TEXT NOT NULL DEFAULT '',
                        origem TEXT NOT NULL DEFAULT 'manual',
                        custo REAL NOT NULL DEFAULT 3,
                        beneficio REAL NOT NULL DEFAULT 3,
                        risco REAL NOT NULL DEFAULT 1,
                        urgencia REAL NOT NULL DEFAULT 3,
                        prioridade REAL NOT NULL DEFAULT 0,
                        estado TEXT NOT NULL DEFAULT 'proposta',
                        motivo TEXT NOT NULL DEFAULT '',
                        chave TEXT NOT NULL DEFAULT '',
                        criado_em TEXT NOT NULL,
                        atualizado_em TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_cur_estado ON oportunidades(estado);
                    CREATE INDEX IF NOT EXISTS idx_cur_chave ON oportunidades(chave);
                    CREATE TABLE IF NOT EXISTS execucoes (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        quando TEXT NOT NULL,
                        projeto TEXT NOT NULL DEFAULT '',
                        acao TEXT NOT NULL,
                        detalhe TEXT NOT NULL DEFAULT ''
                    );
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

    @staticmethod
    def prioridade(custo, beneficio, risco, urgencia) -> float:
        """0 a 100. Benefício/urgência sobem; custo/risco descem. É só ordenação, não promessa."""
        c, b, r, u = _num(custo), _num(beneficio), _num(risco), _num(urgencia)
        valor = (b * u) / max(0.2, c * r)
        return round(max(0.0, min(100.0, valor * 10)), 1)

    def _item(self, ln: sqlite3.Row) -> dict:
        return {"id": ln["id"], "projeto": ln["projeto"], "pergunta": ln["pergunta"],
                "hipotese": ln["hipotese"], "relevancia": ln["relevancia"], "origem": ln["origem"],
                "origem_nome": ORIGENS.get(ln["origem"], ln["origem"]),
                "custo": ln["custo"], "beneficio": ln["beneficio"], "risco": ln["risco"],
                "urgencia": ln["urgencia"], "prioridade": ln["prioridade"], "estado": ln["estado"],
                "estado_nome": ESTADOS.get(ln["estado"], ln["estado"]), "motivo": ln["motivo"],
                "criado_em": ln["criado_em"], "atualizado_em": ln["atualizado_em"]}

    def propor(self, dados: dict) -> dict:
        pergunta = " ".join(str(dados.get("pergunta") or "").split())[:400]
        if len(pergunta) < 8:
            raise ErroCuriosidade("a oportunidade precisa de uma pergunta concreta")
        chave = _chave(pergunta)
        igual = self._exec("SELECT * FROM oportunidades WHERE chave=? AND estado NOT IN ('concluida','descartada') LIMIT 1",
                           (chave,), True)
        if igual:
            return self._item(igual[0])
        origem = str(dados.get("origem") or "manual")
        origem = origem if origem in ORIGENS else "manual"
        custo, beneficio = _num(dados.get("custo")), _num(dados.get("beneficio"))
        risco, urgencia = _num(dados.get("risco"), 1.0), _num(dados.get("urgencia"))
        id_ = uuid.uuid4().hex[:12]
        agora = _agora()
        self._exec(
            "INSERT INTO oportunidades (id,projeto,pergunta,hipotese,relevancia,origem,custo,beneficio,risco,"
            "urgencia,prioridade,estado,motivo,chave,criado_em,atualizado_em) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (id_, str(dados.get("projeto") or "")[:500], pergunta, str(dados.get("hipotese") or "")[:600],
             str(dados.get("relevancia") or "")[:600], origem, custo, beneficio, risco, urgencia,
             self.prioridade(custo, beneficio, risco, urgencia), "proposta",
             str(dados.get("motivo") or "")[:600], chave, agora, agora))
        return self.obter(id_) or {}

    def obter(self, id_: str) -> dict | None:
        linhas = self._exec("SELECT * FROM oportunidades WHERE id=?", (str(id_),), True)
        return self._item(linhas[0]) if linhas else None

    def listar(self, estado: str = "", origem: str = "", limite: int = 100) -> dict:
        sql = "SELECT * FROM oportunidades"
        cond, args = [], []
        if estado in ESTADOS:
            cond.append("estado=?")
            args.append(estado)
        if origem in ORIGENS:
            cond.append("origem=?")
            args.append(origem)
        if cond:
            sql += " WHERE " + " AND ".join(cond)
        sql += " ORDER BY prioridade DESC, atualizado_em DESC LIMIT ?"
        args.append(max(1, min(int(limite or 100), 300)))
        itens = [self._item(ln) for ln in self._exec(sql, tuple(args), True)]
        return {"itens": itens, "resumo": self.resumo(), "origens": ORIGENS, "estados": ESTADOS,
                "limites": self.limites()}

    def resumo(self) -> dict:
        linhas = self._exec("SELECT estado, COUNT(*) AS n FROM oportunidades GROUP BY estado", (), True)
        por = {k: 0 for k in ESTADOS}
        for ln in linhas:
            por[ln["estado"]] = int(ln["n"])
        hoje = time.strftime("%Y-%m-%d", time.localtime())
        # Aprovar/pausar/descartar são ações administrativas, não estudos executados.
        # `estudo` só conta quando não existe um evento `iniciar` para a mesma oportunidade
        # no dia, evitando contar duas vezes o mesmo trabalho.
        feitas_hoje = int(self._exec(
            "SELECT COUNT(*) AS n FROM execucoes e WHERE e.quando LIKE ? AND ("
            "e.acao='iniciar' OR (e.acao='estudo' AND NOT EXISTS ("
            "SELECT 1 FROM execucoes i WHERE i.quando LIKE ? AND i.acao='iniciar' "
            "AND i.detalhe=substr(e.detalhe,1,instr(e.detalhe || ':',':')-1))))",
            (hoje + "%", hoje + "%"), True)[0]["n"])
        return {"total": sum(por.values()), "por_estado": por, "execucoes_hoje": feitas_hoje,
                "pausado": not bool(self.cfg.get("mente_curiosidade_ativa", True))}

    # ---------- limites e controle ----------

    def limites(self) -> dict:
        try:
            bruto = self.cfg.get("mente_curiosidade_max_dia", 8)
            max_dia = 8 if bruto is None or str(bruto).strip() == "" else int(bruto)
        except (TypeError, ValueError):
            max_dia = 8
        return {"ativa": bool(self.cfg.get("mente_curiosidade_ativa", True)),
                "max_por_dia": max(0, min(max_dia, 100)),
                "execucoes_hoje": self.resumo()["execucoes_hoje"]}

    def pode_executar(self) -> tuple[bool, str]:
        lim = self.limites()
        if not lim["ativa"]:
            return False, "a curiosidade está pausada nos Ajustes"
        if lim["max_por_dia"] and lim["execucoes_hoje"] >= lim["max_por_dia"]:
            return False, f"limite diário de {lim['max_por_dia']} estudo(s) atingido"
        return True, ""

    def acao(self, id_: str, acao: str, motivo: str = "") -> dict:
        item = self.obter(id_)
        if not item:
            raise ErroCuriosidade("oportunidade não encontrada", 404)
        alvo = {"aprovar": "aprovada", "pausar": "pausada", "retomar": "aprovada",
                "descartar": "descartada", "concluir": "concluida", "iniciar": "em_estudo"}
        permitidas = {
            "proposta": {"aprovar", "descartar"},
            "aprovada": {"pausar", "iniciar", "descartar"},
            "em_estudo": {"pausar", "concluir", "descartar"},
            "pausada": {"retomar", "descartar"},
            "concluida": set(),
            "descartada": set(),
        }
        if acao not in alvo:
            raise ErroCuriosidade("ação inválida")
        if acao not in permitidas.get(item["estado"], set()):
            raise ErroCuriosidade(f"não é possível executar '{acao}' quando a oportunidade está {item['estado']}")
        self._exec("UPDATE oportunidades SET estado=?, motivo=?, atualizado_em=? WHERE id=?",
                   (alvo[acao], " ".join(str(motivo or item.get("motivo") or "").split())[:600], _agora(), id_))
        self._exec("INSERT INTO execucoes (quando,projeto,acao,detalhe) VALUES (?,?,?,?)",
                   (_agora(), item["projeto"], acao, id_))
        return self.obter(id_) or {}

    def registrar_estudo(self, id_: str, detalhe: str = "") -> None:
        item = self.obter(id_)
        self._exec("INSERT INTO execucoes (quando,projeto,acao,detalhe) VALUES (?,?,?,?)",
                   (_agora(), (item or {}).get("projeto", ""), "estudo", f"{id_}: {detalhe}"[:500]))

    # ---------- geração a partir de fatos observáveis ----------

    def do_brain(self, rede) -> list[dict]:
        """Lacunas reais da rede: precisa revisar, baixa confiança ou sem fonte."""
        saida = []
        resumo = rede.resumo()
        for item in rede.listar(limite=60)["itens"]:
            if item["estado"] == "precisa_revisar":
                saida.append(self.propor({
                    "pergunta": f"O conhecimento «{item['titulo']}» ainda é válido e pode ser validado?",
                    "hipotese": "uma verificação independente (teste ou fonte atual) resolve a dúvida",
                    "relevancia": "conhecimento marcado para revisão pode induzir erro em tarefas futuras",
                    "origem": "brain", "custo": 2, "beneficio": 4, "risco": 1, "urgencia": 4,
                    "motivo": f"neurônio {item['id']} em estado precisa_revisar",
                }))
            elif item["confianca"] < 0.4 and item["estado"] != "validado":
                saida.append(self.propor({
                    "pergunta": f"Como elevar a confiança do conhecimento «{item['titulo']}»?",
                    "hipotese": "falta evidência reproduzível ou fonte primária",
                    "relevancia": "confiança baixa limita o reuso seguro",
                    "origem": "brain", "custo": 2, "beneficio": 3, "risco": 1, "urgencia": 3,
                    "motivo": f"confiança {int(item['confianca'] * 100)}% no neurônio {item['id']}",
                }))
            if len(saida) >= 6:
                break
        if not resumo["total"]:
            saida.append(self.propor({
                "pergunta": "Quais conhecimentos do projeto atual merecem virar neurônios reutilizáveis?",
                "hipotese": "analisar o projeto e registrar o que for verificado reduz retrabalho",
                "relevancia": "a rede está vazia; começar pelos fatos do projeto evita conhecimento inventado",
                "origem": "brain", "custo": 2, "beneficio": 4, "risco": 1, "urgencia": 3,
                "motivo": "rede de conhecimento vazia",
            }))
        return saida

    def de_erros(self, aprendizado) -> list[dict]:
        saida = []
        try:
            dados = aprendizado.listar()
        except Exception:  # noqa: BLE001 — curiosidade nunca derruba a interface
            return saida
        for erro in (dados.get("erros") or [])[:6]:
            vezes = int(erro.get("vezes") or 0)
            if vezes < 2:
                continue
            msg = str(erro.get("mensagem") or erro.get("chave") or "")[:180]
            saida.append(self.propor({
                "pergunta": f"Por que o erro «{msg}» já aconteceu {vezes} vezes e como impedir a repetição?",
                "hipotese": "há uma causa estrutural (ambiente, versão ou padrão de código) ainda não tratada",
                "relevancia": "erro recorrente custa tempo em todo projeto",
                "origem": "erro", "custo": 2, "beneficio": 4, "risco": 1, "urgencia": 4,
                "motivo": f"erro registrado {vezes} vezes no diário",
            }))
        return saida

    def de_projeto(self, tarefas: list[dict]) -> list[dict]:
        saida = []
        for t in tarefas or []:
            if not isinstance(t, dict):
                continue
            if str(t.get("estado")) not in ("bloqueada", "falha"):
                continue
            titulo = str(t.get("titulo") or "")[:160]
            if not titulo:
                continue
            saida.append(self.propor({
                "pergunta": f"Como destravar a tarefa «{titulo}»?",
                "hipotese": "a falha tem causa reproduzível que ainda não foi isolada",
                "relevancia": "a tarefa bloqueada impede a entrega do projeto",
                "origem": "projeto", "custo": 3, "beneficio": 5, "risco": 2, "urgencia": 5,
                "motivo": str(t.get("erro") or "tarefa bloqueada")[:300],
            }))
        return saida

    def da_ideia(self, texto: str, projeto: str = "") -> dict:
        texto = " ".join(str(texto or "").split())[:300]
        if len(texto) < 6:
            raise ErroCuriosidade("descreva a ideia com pelo menos algumas palavras")
        return self.propor({
            "pergunta": f"Vale a pena estudar e aplicar: {texto}?",
            "hipotese": "a ideia pode reduzir trabalho ou melhorar o resultado atual",
            "relevancia": "ideia registrada pelo usuário no Brain",
            "origem": "ideia", "custo": 2, "beneficio": 4, "risco": 2, "urgencia": 2,
            "projeto": projeto, "motivo": texto,
        })
