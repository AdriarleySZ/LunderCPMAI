"""Métricas reais de cada chamada ao modelo: sucesso, tempo e custo por tipo de tarefa.

Alimenta o roteador (qual modelo usar) e os evals. Uma linha por tentativa; o `ok` vem do JUIZ DE
AMBIENTE (testes, lint, tipos), não da opinião de outro modelo. SQLite local, só biblioteca padrão.
"""
from __future__ import annotations

import math
import sqlite3
import statistics
import threading
import time
from pathlib import Path

ESQUEMA = """
CREATE TABLE IF NOT EXISTS chamadas (
    id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, tarefa TEXT, papel TEXT, categoria TEXT, modelo TEXT,
    ok INTEGER, forca TEXT, tempo_s REAL, custo REAL, tokens_in INTEGER, tokens_out INTEGER,
    tentativa INTEGER, origem TEXT);
CREATE INDEX IF NOT EXISTS idx_chamadas_cat ON chamadas(categoria, modelo);
"""


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Intervalo de confiança de 95% para uma proporção (honesto com amostras pequenas)."""
    if n <= 0:
        return 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    centro = (p + z * z / (2 * n)) / d
    meia = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, centro - meia), min(1.0, centro + meia)


def custo_da_resposta(dados) -> dict:
    """Extrai custo e tokens de uma resposta do LunderCode Core, de forma defensiva (formatos variam por versão).

    Soma todos os campos `cost` numéricos e os `tokens` ({input, output, ...}) encontrados. Se a versão
    do LunderCode Core não informar nada, devolve zeros — e o relatório mostra "n/d" em vez de inventar.
    """
    total = {"custo": 0.0, "tokens_in": 0, "tokens_out": 0, "visto": False}

    def visitar(x, nivel=0):
        if nivel > 6:
            return
        if isinstance(x, dict):
            c = x.get("cost")
            if isinstance(c, (int, float)) and not isinstance(c, bool):
                total["custo"] += float(c)
                total["visto"] = True
            t = x.get("tokens")
            if isinstance(t, dict):
                ent, sai = t.get("input"), t.get("output")
                if isinstance(ent, (int, float)):
                    total["tokens_in"] += int(ent)
                    total["visto"] = True
                if isinstance(sai, (int, float)):
                    total["tokens_out"] += int(sai)
                    total["visto"] = True
            for v in x.values():
                if isinstance(v, (dict, list)):
                    visitar(v, nivel + 1)
        elif isinstance(x, list):
            for v in x[:200]:
                visitar(v, nivel + 1)

    visitar(dados)
    return total


class Metricas:
    def __init__(self, arquivo: Path):
        self.arquivo = Path(arquivo)
        self.arquivo.parent.mkdir(parents=True, exist_ok=True)
        self._trava = threading.Lock()
        with self._trava:
            con = self._con()
            try:
                con.executescript(ESQUEMA)
                con.commit()
            finally:
                con.close()

    def _con(self) -> sqlite3.Connection:
        con = sqlite3.connect(str(self.arquivo), timeout=10)
        con.row_factory = sqlite3.Row
        return con

    def registrar(self, tarefa: str, papel: str, categoria: str, modelo: str, ok: bool, tempo_s: float = 0.0,
                  custo: float | None = None, tokens_in: int = 0, tokens_out: int = 0, tentativa: int = 0,
                  forca: str = "", origem: str = "lab") -> None:
        with self._trava:
            con = self._con()
            try:
                con.execute("INSERT INTO chamadas (ts,tarefa,papel,categoria,modelo,ok,forca,tempo_s,custo,tokens_in,"
                            "tokens_out,tentativa,origem) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                            (time.time(), tarefa, papel, categoria, modelo or "(padrão)", int(bool(ok)), forca,
                             float(tempo_s or 0), None if custo is None else float(custo), int(tokens_in or 0),
                             int(tokens_out or 0), int(tentativa), origem))
                con.commit()
            finally:
                con.close()

    def _linhas(self, categoria: str = "", modelo: str = "", apenas_fortes: bool = True) -> list[sqlite3.Row]:
        sql, args = "SELECT * FROM chamadas WHERE 1=1", []
        if categoria:
            sql += " AND categoria=?"
            args.append(categoria)
        if modelo:
            sql += " AND modelo=?"
            args.append(modelo)
        if apenas_fortes:      # sem teste de verdade o `ok` é só "o agente respondeu": não serve para decidir modelo
            sql += " AND forca='forte'"
        with self._trava:
            con = self._con()
            try:
                return con.execute(sql, args).fetchall()
            finally:
                con.close()

    def resumo(self, categoria: str = "", modelo: str = "", apenas_fortes: bool = True) -> list[dict]:
        grupos: dict[tuple, list] = {}
        for r in self._linhas(categoria, modelo, apenas_fortes):
            grupos.setdefault((r["categoria"], r["modelo"]), []).append(r)
        saida = []
        for (cat, mod), rs in sorted(grupos.items()):
            n, k = len(rs), sum(r["ok"] for r in rs)
            custos = [r["custo"] for r in rs if r["custo"] is not None]
            lo, hi = wilson(k, n)
            saida.append({
                "categoria": cat, "modelo": mod, "n": n, "ok": k, "taxa": k / n, "ic": (lo, hi),
                "tempo_mediano_s": statistics.median([r["tempo_s"] for r in rs]),
                "custo_medio": (sum(custos) / len(custos)) if custos else None,
                "custo_por_acerto": (sum(custos) / k) if custos and k else None,
            })
        return saida

    def melhor_modelo(self, categoria: str, candidatos: list[str], minimo_n: int = 5,
                      taxa_minima: float = 0.75) -> dict | None:
        """O modelo MAIS BARATO (entre os candidatos) que comprovadamente acerta esta categoria.

        Só decide com dados: n >= minimo_n e taxa observada >= taxa_minima. Sem custo medido, desempata por tempo.
        Devolve None quando não há evidência suficiente (o chamador usa a política padrão).
        """
        aptos = []
        for s in self.resumo(categoria):
            if s["modelo"] in candidatos and s["n"] >= minimo_n and s["taxa"] >= taxa_minima:
                chave = s["custo_por_acerto"] if s["custo_por_acerto"] is not None else float("inf")
                aptos.append((chave, s["tempo_mediano_s"], s))
        if not aptos:
            return None
        return sorted(aptos, key=lambda x: (x[0], x[1]))[0][2]

    def total(self) -> int:
        with self._trava:
            con = self._con()
            try:
                return int(con.execute("SELECT COUNT(*) FROM chamadas").fetchone()[0])
            finally:
                con.close()
