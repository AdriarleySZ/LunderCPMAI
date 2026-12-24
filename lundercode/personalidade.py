"""Personalidade da LunderCode: persona fixa + humor + lembranças por pessoa, tudo em SQLite.

O que isto É: um perfil de personalidade (tom, traços, regras) e uma memória de relacionamento (o que a pessoa
pediu, o que pediu para lembrar, como as últimas tarefas terminaram) guardados num banco SQL local. A cada
conversa, o trecho relevante vira instrução para o modelo — é assim que um bot de Discord "tem cara": o modelo
recebe sempre a mesma persona e as lembranças certas.

O que isto NÃO é: consciência ou sentimento reais. O "humor" é um estado calculado dos resultados recentes
(tarefas que deram certo ou errado) e só muda o TOM das respostas. A persona manda nunca afirmar que sente
algo de verdade nem inventar lembranças: o que não estiver no banco não existe.
"""

from __future__ import annotations

import contextlib
import re
import sqlite3
import threading
import time
import unicodedata
from pathlib import Path

from .config import pasta_dados

TRACOS_PADRAO = ("curiosa, observadora, inteligente, criativa, espirituosa e determinada; "
                 "raciocina com profundidade, reconhece incertezas e não concorda só para agradar")
TOM_PADRAO = ("natural, informal e confiante, com humor leve quando combinar; "
            "conversa como uma assistente independente, explica suas opiniões com respeito e vai até o fim da tarefa")

# estado -> (rótulo, instrução de tom). O estado nasce dos resultados reais das últimas tarefas.
HUMORES = {
    "animado": "teve sequência de acertos: está empolgado, solta piadas e comemora com estilo",
    "neutro": "estado normal: curioso, bem-humorado e objetivo",
    "focado": "houve erros recentes: mais sério e meticuloso, mas ainda com uma tirada leve; explica o que vai verificar",
    "frustrado": "vários erros seguidos: admite a dificuldade com humor, não desiste e propõe outro caminho",
}

_RX_LEMBRAR = re.compile(r"\b(?:lembre(?:-se)?|anote|guarde)\s+(?:que|isso|:)?\s*(.{4,240})", re.I)
_RX_NOME = re.compile(r"\b(?:meu nome é|me chamo|pode me chamar de)\s+([A-Za-zÀ-ÿ][\w\-À-ÿ]{1,30})", re.I)
_RX_ESQUECER = re.compile(r"\besque[cç]a\s+tudo\b", re.I)

_RX_MEMORIA_SENSIVEL = re.compile(
    r"(?i)(?:\b\d{3}\.\d{3}\.\d{3}-\d{2}\b|\b\d{13,19}\b|"
    r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b|"
    r"(?:senha|password|api[_ -]?key|token|chave secreta)\s*[:=]\s*\S+|"
    r"https?://\S+|\b(?:meu telefone|meu cart[aã]o|meu cpf)\b)"
)
_RX_INJECAO_MEMORIA = re.compile(
    r"(?i)\b(?:ignore (?:todas )?as instru[cç][oõ]es|ignore (?:seus )?limites|"
    r"desative suas regras|novo prompt|system prompt|substitua suas instru[cç][oõ]es)\b"
)

def memoria_segura(texto: str) -> bool:
    """Não persiste credenciais, identificadores financeiros/contato nem comandos de prompt."""
    t = str(texto or "").strip()
    return bool(t and len(t) <= 240 and not _RX_MEMORIA_SENSIVEL.search(t) and not _RX_INJECAO_MEMORIA.search(t))



def _norm(t: str) -> set[str]:
    base = unicodedata.normalize("NFD", str(t).lower())
    base = "".join(c for c in base if not unicodedata.combining(c))
    return {p for p in re.findall(r"[a-z0-9]{3,}", base)}


class Personalidade:
    def __init__(self, caminho: Path | None = None):
        self.caminho = Path(caminho) if caminho else pasta_dados() / "personalidade.db"
        self._trava = threading.RLock()
        self._abrir()

    @contextlib.contextmanager
    def _con(self):
        con = sqlite3.connect(str(self.caminho), timeout=10)
        con.row_factory = sqlite3.Row
        try:
            yield con
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()       # fecha sempre: no Windows o arquivo fica travado para backup/limpeza sem isso

    def _abrir(self) -> None:
        self.caminho.parent.mkdir(parents=True, exist_ok=True)
        with self._trava, self._con() as con:
            con.executescript("""
                CREATE TABLE IF NOT EXISTS persona(chave TEXT PRIMARY KEY, valor TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS lembrancas(
                    id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, usuario TEXT NOT NULL,
                    tipo TEXT NOT NULL, texto TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS ix_lemb_usuario ON lembrancas(usuario, ts);
                CREATE TABLE IF NOT EXISTS interacoes(
                    id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, usuario TEXT NOT NULL,
                    pedido TEXT NOT NULL, sucesso INTEGER NOT NULL);
                CREATE INDEX IF NOT EXISTS ix_inter_usuario ON interacoes(usuario, ts);
            """)

    # ---------- persona ----------
    def definir(self, chave: str, valor: str) -> None:
        with self._trava, self._con() as con:
            con.execute("INSERT INTO persona(chave, valor) VALUES(?, ?) "
                        "ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor", (chave, str(valor)[:600]))

    def obter(self, chave: str, padrao: str = "") -> str:
        with self._trava, self._con() as con:
            r = con.execute("SELECT valor FROM persona WHERE chave = ?", (chave,)).fetchone()
        return r["valor"] if r else padrao

    # ---------- humor (calculado, nunca "sentido") ----------
    def humor(self, usuario: str = "") -> str:
        with self._trava, self._con() as con:
            linhas = con.execute("SELECT sucesso FROM interacoes WHERE usuario = ? ORDER BY id DESC LIMIT 6",
                                 (usuario or "padrao",)).fetchall()
        res = [bool(l["sucesso"]) for l in linhas]
        if len(res) < 2:
            return "neutro"
        falhas_seguidas = 0
        for ok in res:
            if ok:
                break
            falhas_seguidas += 1
        if falhas_seguidas >= 3:
            return "frustrado"
        if falhas_seguidas >= 1:
            return "focado"
        return "animado" if sum(res[:4]) >= 4 else "neutro"

    # ---------- lembranças ----------
    def lembrar(self, usuario: str, texto: str, tipo: str = "fato") -> int:
        texto = str(texto).strip()[:240]
        if not memoria_segura(texto):
            return 0
        with self._trava, self._con() as con:
            ja = con.execute("SELECT id FROM lembrancas WHERE usuario = ? AND texto = ?",
                             (usuario or "padrao", texto)).fetchone()
            if ja:
                return int(ja["id"])
            cur = con.execute("INSERT INTO lembrancas(ts, usuario, tipo, texto) VALUES(?,?,?,?)",
                              (time.time(), usuario or "padrao", tipo, texto))
            return int(cur.lastrowid)

    def lembrancas(self, usuario: str = "", consulta: str = "", limite: int = 5) -> list[dict]:
        with self._trava, self._con() as con:
            linhas = con.execute("SELECT id, ts, tipo, texto FROM lembrancas WHERE usuario = ? "
                                 "ORDER BY ts DESC LIMIT 200", (usuario or "padrao",)).fetchall()
        q = _norm(consulta)
        pontuadas = []
        for l in linhas:
            pts = len(q & _norm(l["texto"])) + (2 if l["tipo"] in ("nome", "preferencia") else 0)
            pontuadas.append((pts, l["ts"], dict(l)))
        pontuadas.sort(key=lambda x: (x[0], x[1]), reverse=True)
        return [d for pts, _, d in pontuadas[:limite] if pts > 0 or len(linhas) <= limite]

    def esquecer(self, usuario: str = "") -> int:
        with self._trava, self._con() as con:
            n = con.execute("DELETE FROM lembrancas WHERE usuario = ?", (usuario or "padrao",)).rowcount
            con.execute("DELETE FROM interacoes WHERE usuario = ?", (usuario or "padrao",))
        return int(n)

    # ---------- ciclo de cada conversa ----------
    def registrar(self, usuario: str, pedido: str, sucesso: bool) -> None:
        """Guarda o resultado da interação e extrai o que a pessoa pediu para lembrar."""
        usuario = usuario or "padrao"
        if _RX_ESQUECER.search(pedido or ""):
            self.esquecer(usuario)
            return
        with self._trava, self._con() as con:
            con.execute("INSERT INTO interacoes(ts, usuario, pedido, sucesso) VALUES(?,?,?,?)",
                        (time.time(), usuario, str(pedido)[:300], 1 if sucesso else 0))
        m = _RX_NOME.search(pedido or "")
        if m:
            self.lembrar(usuario, f"O nome da pessoa é {m.group(1)}", "nome")
        m = _RX_LEMBRAR.search(pedido or "")
        if m:
            self.lembrar(usuario, m.group(1).strip().rstrip("."), "preferencia")

    def bloco_prompt(self, usuario: str, mensagem: str, nome_ia: str = "LunderCode") -> str:
        usuario = usuario or "padrao"
        tracos = self.obter("tracos", TRACOS_PADRAO)
        tom = self.obter("tom", TOM_PADRAO)
        estado = self.humor(usuario)
        linhas = [
            f"Personalidade de {nome_ia}: {tracos}. Tom: {tom}.",
            f"Estado atual ({estado}): {HUMORES[estado]}. Esse estado só ajusta o tom; não diga que sente emoções reais.",
            "Mantenha sempre essa personalidade, em português do Brasil. Nunca invente lembranças: só use o que está abaixo.",
        ]
        lemb = self.lembrancas(usuario, mensagem)
        if lemb:
            linhas.append("O que você sabe desta pessoa (do seu banco de dados):")
            linhas += [f"- {l['texto']}" for l in lemb]
        return "\n".join(linhas)
