"""Memória da LunderCode: aprende com os próprios erros, sem treinar nenhum modelo.

Tudo num arquivo SQLite local (aprendizado.db, na pasta de dados). Domínios: "blender" (modelagem), "animacao" e "codigo".
  1. diário de erros: cada erro é guardado com uma chave normalizada (sem números nem caminhos);
  2. receitas: o que deu certo (modelagem só depois de inspecionar E renderizar; código quando consertou um erro);
  3. regras: erro que já tem conserto vira aviso, com o código que resolveu, na próxima vez que aparecer;
  4. lições: frases curtas que a própria LunderCode anota ("no Blender 4 use X em vez de Y");
  5. votos: 👍 e 👎 do usuário ajustam a nota da receita; nota muito ruim tira a receita das sugestões.
"""

import re
import sqlite3
import threading
import time
from pathlib import Path

ESQUEMA = """
CREATE TABLE IF NOT EXISTS erros (
    chave TEXT PRIMARY KEY, dominio TEXT, mensagem TEXT, vezes INTEGER DEFAULT 0,
    receita_conserto INTEGER, atualizado REAL);
CREATE TABLE IF NOT EXISTS receitas (
    id INTEGER PRIMARY KEY AUTOINCREMENT, dominio TEXT, peca TEXT, descricao TEXT, codigo TEXT,
    arquivo TEXT, verificada INTEGER DEFAULT 0, pontos INTEGER DEFAULT 0, usos INTEGER DEFAULT 0, criada REAL);
CREATE TABLE IF NOT EXISTS licoes (
    id INTEGER PRIMARY KEY AUTOINCREMENT, dominio TEXT, texto TEXT, criada REAL);
CREATE TABLE IF NOT EXISTS licoes_v (
    id INTEGER PRIMARY KEY AUTOINCREMENT, dominio TEXT, texto TEXT, chave_erro TEXT DEFAULT '',
    estado TEXT DEFAULT 'candidata', evidencia TEXT DEFAULT '', criada REAL, validada_em REAL DEFAULT 0,
    usos INTEGER DEFAULT 0, ajudou INTEGER DEFAULT 0, atrapalhou INTEGER DEFAULT 0, motivo_baixa TEXT DEFAULT '');
"""
MINIMO_USOS_PARA_AVALIAR = 5      # só julga uma lição depois de vê-la em ação algumas vezes
TAXA_MINIMA_DE_AJUDA = 0.4        # abaixo disso, a lição é aposentada
VALIDADE_CANDIDATA_S = 30 * 86400  # candidata que ninguém comprovou em 30 dias é descartada
NOTA_MINIMA = -2          # receita com nota abaixo disso sai das sugestões
MODELAGEM = ("blender", "animacao")
_TRAVA = threading.Lock()
_STOP = {"com", "uma", "para", "por", "que", "the", "and", "das", "dos", "del", "bpy", "ops", "data", "objects", "context"}


def caminho_padrao() -> Path:
    from .config import pasta_dados
    return pasta_dados() / "aprendizado.db"


def dominio_do_codigo(codigo: str) -> str:
    """Script que mexe com esqueleto/keyframes é "animacao"; o resto de modelagem é "blender"."""
    return "animacao" if re.search(r"keyframe_insert|animation_data|bpy\.data\.actions|armature|pose\.bones|fcurve", codigo, re.I) else "blender"


def chave_erro(mensagem: str) -> str:
    """Mesmo erro, mesma chave: tira números, caminhos e espaços sobrando; fica com a linha do erro."""
    linhas = [l.strip() for l in str(mensagem).splitlines() if l.strip()]
    tipo = [l for l in linhas if re.match(r"^\w+(Error|Exception)\b", l)]
    if not tipo:   # compilador/Luau: a linha que diz "error:" é mais precisa que a última ("BUILD FAILED")
        tipo = [l for l in linhas if re.search(r"\b(?:error|erro)\b\s*:|attempt to|unexpected symbol|cannot find symbol", l, re.I)]
    base = (tipo[-1] if tipo else (linhas[-1] if linhas else "erro desconhecido")).lower()
    base = re.sub(r'\[string "[^"]*"\]', "[string]", base)
    base = re.sub(r"[a-z]:\\\S+|/\S+", "<arq>", base)
    base = re.sub(r"0x[0-9a-f]+|\d+(\.\d+)?", "#", base)
    return re.sub(r"\s+", " ", base).strip()[:200]


def _tokens(texto: str) -> set[str]:
    return {t for t in re.findall(r"[a-zà-ú0-9_]{3,}", str(texto).lower()) if t not in _STOP}


def _doms(dominio) -> tuple:
    return (dominio,) if isinstance(dominio, str) else tuple(dominio)


class Aprendizado:
    def __init__(self, caminho: Path):
        self.caminho = Path(caminho)
        self.caminho.parent.mkdir(parents=True, exist_ok=True)
        con = self._conectar()
        try:
            con.executescript(ESQUEMA)
            con.commit()
        finally:
            con.close()
        from .seguranca import proteger_arquivo
        proteger_arquivo(self.caminho)

    def _conectar(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.caminho, timeout=5)
        con.row_factory = sqlite3.Row
        return con

    def _escrever(self, sql: str, args=()):
        with _TRAVA:
            con = self._conectar()
            try:
                c = con.execute(sql, args)
                con.commit()
                return c.lastrowid, c.rowcount
            finally:
                con.close()

    def _ler(self, sql: str, args=()) -> list[dict]:
        with _TRAVA:
            con = self._conectar()
            try:
                return [dict(r) for r in con.execute(sql, args).fetchall()]
            finally:
                con.close()

    # ---------- 1. diário de erros ----------
    def registrar_erro(self, dominio: str, peca: str, mensagem: str) -> dict:
        chave = chave_erro(mensagem)
        self._escrever(
            "INSERT INTO erros(chave, dominio, mensagem, vezes, atualizado) VALUES(?,?,?,1,?) "
            "ON CONFLICT(chave) DO UPDATE SET vezes = vezes + 1, atualizado = excluded.atualizado",
            (chave, dominio, str(mensagem)[-600:], time.time()))
        linha = self._ler("SELECT vezes, receita_conserto FROM erros WHERE chave = ?", (chave,))[0]
        return {"chave": chave, "vezes": linha["vezes"], "receita": linha["receita_conserto"], "peca": peca}

    def conserto_conhecido(self, dominio, mensagem: str) -> dict | None:
        d = _doms(dominio)
        linha = self._ler(f"SELECT vezes, receita_conserto FROM erros WHERE chave = ? AND dominio IN ({','.join('?' * len(d))})",
                          (chave_erro(mensagem), *d))
        return linha[0] if linha and linha[0]["receita_conserto"] else None

    def ligar_erros(self, chaves: list[str], receita_id: int) -> None:
        for chave in set(chaves):
            self._escrever("UPDATE erros SET receita_conserto = ? WHERE chave = ?", (receita_id, chave))

    def codigo_da_receita(self, rid: int) -> str:
        linha = self._ler("SELECT codigo FROM receitas WHERE id = ?", (rid,))
        return linha[0]["codigo"] if linha else ""

    # ---------- 2. receitas ----------
    def registrar_receita(self, dominio: str, peca: str, descricao: str, codigo: str, arquivo: str = "",
                          verificada: bool = False) -> int:
        rid, _ = self._escrever(
            "INSERT INTO receitas(dominio, peca, descricao, codigo, arquivo, verificada, criada) VALUES(?,?,?,?,?,?,?)",
            (dominio, peca, descricao[:200], codigo[:60000], Path(arquivo).name if arquivo else "", 1 if verificada else 0, time.time()))
        return rid

    def verificar_arquivo(self, arquivo: str, com_animacao: bool = True) -> int | None:
        """A receita mais recente que gerou esse arquivo vira verificada. Receita de animação só se o arquivo tem animação."""
        nome = Path(arquivo).name
        achado = self._ler("SELECT id, dominio FROM receitas WHERE arquivo = ? AND verificada = 0 ORDER BY id DESC LIMIT 1", (nome,))
        if not achado or (achado[0]["dominio"] == "animacao" and not com_animacao):
            return None
        self._escrever("UPDATE receitas SET verificada = 1 WHERE id = ?", (achado[0]["id"],))
        return achado[0]["id"]

    def receita(self, rid: int) -> dict | None:
        linha = self._ler("SELECT * FROM receitas WHERE id = ?", (rid,))
        if not linha:
            return None
        self._escrever("UPDATE receitas SET usos = usos + 1 WHERE id = ?", (rid,))
        return linha[0]

    def buscar(self, dominio, consulta: str, limite: int = 3) -> list[dict]:
        """Receitas verificadas e bem avaliadas, ordenadas pela parecença com a consulta (nome da peça, descrição)."""
        d = _doms(dominio)
        q = _tokens(consulta)
        linhas = self._ler(f"SELECT id, dominio, peca, descricao, codigo, pontos, usos FROM receitas "
                           f"WHERE dominio IN ({','.join('?' * len(d))}) AND verificada = 1 AND pontos > ?", (*d, NOTA_MINIMA))
        achados = []
        for l in linhas:
            r = _tokens(f"{l['peca']} {l['descricao']} {l['codigo'][:1500]}")
            if not r:
                continue
            parecenca = len(q & r) / ((len(q) * len(r)) ** 0.5) if q else 0.0
            if q and parecenca == 0:
                continue
            achados.append({"id": l["id"], "dominio": l["dominio"], "peca": l["peca"], "descricao": l["descricao"],
                            "nota": l["pontos"], "usos": l["usos"], "parecenca": round(parecenca, 2)})
        if q:
            achados.sort(key=lambda x: (-x["parecenca"], -x["nota"], -x["usos"]))
        else:   # sem consulta: as melhores avaliadas
            achados.sort(key=lambda x: (-x["nota"], -x["usos"]))
        return achados[:max(1, limite)]

    # ---------- 3. regras (erros que já têm conserto) ----------
    def regras(self, dominio, limite: int = 6, minimo_vezes: int = 2) -> list[str]:
        d = _doms(dominio)
        linhas = self._ler("SELECT e.mensagem, e.vezes, r.peca, r.id FROM erros e JOIN receitas r ON r.id = e.receita_conserto "
                           f"WHERE e.dominio IN ({','.join('?' * len(d))}) AND e.vezes >= ? ORDER BY e.vezes DESC LIMIT ?",
                           (*d, minimo_vezes, limite))
        return [f"Erro que já voltou {l['vezes']} vezes: «{l['mensagem'].strip().splitlines()[-1][:160]}». "
                f"Resolvido antes com a receita #{l['id']} ({l['peca']})." for l in linhas]

    # ---------- 4. lições ----------
    def anotar_licao(self, dominio: str, texto: str) -> int:
        texto = " ".join(str(texto).split())[:300]
        if not texto:
            return 0
        igual = self._ler("SELECT id FROM licoes WHERE dominio = ? AND texto = ?", (dominio, texto))
        if igual:
            return igual[0]["id"]
        rid, _ = self._escrever("INSERT INTO licoes(dominio, texto, criada) VALUES(?,?,?)", (dominio, texto, time.time()))
        return rid

    def licoes(self, dominio, limite: int = 10) -> list[str]:
        d = _doms(dominio)
        return [l["texto"] for l in self._ler(f"SELECT texto FROM licoes WHERE dominio IN ({','.join('?' * len(d))}) "
                                              "ORDER BY id DESC LIMIT ?", (*d, limite))]

    def para_o_prompt(self, dominios, limite: int = 8) -> str:
        """Texto curto com o que a LunderCode já aprendeu, para entrar nas instruções de cada trabalho."""
        linhas = [f"- {r}" for r in self.regras(dominios, limite, minimo_vezes=1)]
        linhas += [f"- {l}" for l in self.licoes(dominios, limite)]
        if not linhas:
            return ""
        return ("MEMÓRIA DA LUNDERCODE (erros que já aconteceram e lições aprendidas; NÃO repita esses erros):\n"
                + "\n".join(linhas[:limite * 2]) + "\n")

    # ---------- 4b. lições VALIDADAS (só entram no prompt depois de comprovadas) ----------
    def propor_licao(self, dominio: str, texto: str, chave_erro: str = "") -> int:
        """Registra uma hipótese. Ela NÃO vai para o prompt até `validar_licao` ser chamada com evidência."""
        texto = " ".join(str(texto).split())[:300]
        if not texto:
            return 0
        igual = self._ler("SELECT id FROM licoes_v WHERE dominio = ? AND texto = ? AND estado != 'aposentada'", (dominio, texto))
        if igual:
            return igual[0]["id"]
        rid, _ = self._escrever("INSERT INTO licoes_v(dominio, texto, chave_erro, criada) VALUES(?,?,?,?)",
                                (dominio, texto, str(chave_erro)[:200], time.time()))
        return rid

    def validar_licao(self, lid: int, antes_falhou: bool, depois_passou: bool, evidencia: str) -> bool:
        """Confirma a lição SÓ se o ambiente falhou antes E passou depois, com evidência escrita."""
        if not (antes_falhou and depois_passou and str(evidencia).strip()):
            return False
        _, n = self._escrever("UPDATE licoes_v SET estado='validada', evidencia=?, validada_em=? "
                              "WHERE id=? AND estado='candidata'", (str(evidencia)[:400], time.time(), int(lid)))
        return n > 0

    def licoes_validadas(self, dominio, limite: int = 6) -> list[dict]:
        d = _doms(dominio)
        return self._ler(f"SELECT id, texto, chave_erro, usos, ajudou, atrapalhou FROM licoes_v "
                         f"WHERE estado='validada' AND dominio IN ({','.join('?' * len(d))}) "
                         "ORDER BY (ajudou - atrapalhou) DESC, validada_em DESC LIMIT ?", (*d, limite))

    def para_o_prompt_validado(self, dominio, limite: int = 6) -> tuple[str, list[int]]:
        ls = self.licoes_validadas(dominio, limite)
        if not ls:
            return "", []
        texto = ("LIÇÕES JÁ COMPROVADAS neste projeto (resolveram erros reais; use-as, mas confirme que ainda se aplicam):\n"
                 + "\n".join(f"- {l['texto']}" for l in ls) + "\n")
        return texto, [l["id"] for l in ls]

    def registrar_uso(self, ids: list[int], sucesso: bool) -> list[int]:
        """Depois de uma tarefa que usou estas lições: conta se ajudou ou não e aposenta as que não ajudam.

        A atribuição é grosseira (a tarefa pode ter falhado por outro motivo), por isso só se aposenta depois de
        MINIMO_USOS_PARA_AVALIAR usos e com taxa de ajuda abaixo de TAXA_MINIMA_DE_AJUDA. Devolve os ids aposentados.
        """
        aposentadas = []
        for lid in ids:
            self._escrever("UPDATE licoes_v SET usos = usos + 1, ajudou = ajudou + ?, atrapalhou = atrapalhou + ? "
                           "WHERE id=? AND estado='validada'", (1 if sucesso else 0, 0 if sucesso else 1, int(lid)))
            l = self._ler("SELECT usos, ajudou FROM licoes_v WHERE id=? AND estado='validada'", (int(lid),))
            if l and l[0]["usos"] >= MINIMO_USOS_PARA_AVALIAR and l[0]["ajudou"] / l[0]["usos"] < TAXA_MINIMA_DE_AJUDA:
                self.aposentar_licao(int(lid), f"ajudou em {l[0]['ajudou']} de {l[0]['usos']} usos")
                aposentadas.append(int(lid))
        return aposentadas

    def aposentar_licao(self, lid: int, motivo: str) -> bool:
        return self._escrever("UPDATE licoes_v SET estado='aposentada', motivo_baixa=? WHERE id=? AND estado!='aposentada'",
                              (str(motivo)[:200], int(lid)))[1] > 0

    def podar_candidatas(self) -> int:
        return self._escrever("DELETE FROM licoes_v WHERE estado='candidata' AND criada < ?",
                              (time.time() - VALIDADE_CANDIDATA_S,))[1]

    # ---------- 5. votos ----------
    def votar(self, rid: int, positivo: bool) -> dict | None:
        self._escrever("UPDATE receitas SET pontos = pontos + ? WHERE id = ?", (1 if positivo else -1, rid))
        linha = self._ler("SELECT id, peca, pontos FROM receitas WHERE id = ?", (rid,))
        return linha[0] if linha else None

    # ---------- interface ----------
    def listar(self) -> dict:
        receitas = self._ler("SELECT id, dominio, peca, descricao, verificada, pontos, usos FROM receitas ORDER BY id DESC LIMIT 60")
        erros = self._ler("SELECT chave, dominio, mensagem, vezes, receita_conserto FROM erros ORDER BY atualizado DESC LIMIT 60")
        for e in erros:
            e["mensagem"] = e["mensagem"].strip().splitlines()[-1][:200] if e["mensagem"].strip() else e["chave"]
        licoes = self._ler("SELECT id, dominio, texto FROM licoes ORDER BY id DESC LIMIT 60")
        validadas = self._ler("SELECT id, dominio, texto, estado, usos, ajudou, atrapalhou, motivo_baixa FROM licoes_v "
                              "ORDER BY id DESC LIMIT 60")
        return {"receitas": receitas, "erros": erros, "licoes": licoes, "licoes_validadas": validadas}

    def apagar(self, tipo: str, ident) -> bool:
        if tipo == "receita":
            self._escrever("UPDATE erros SET receita_conserto = NULL WHERE receita_conserto = ?", (int(ident),))
            return self._escrever("DELETE FROM receitas WHERE id = ?", (int(ident),))[1] > 0
        if tipo == "erro":
            return self._escrever("DELETE FROM erros WHERE chave = ?", (str(ident),))[1] > 0
        if tipo == "licao":
            return self._escrever("DELETE FROM licoes WHERE id = ?", (int(ident),))[1] > 0
        return False

    def resumo(self, dominio=None) -> dict:
        d = _doms(dominio) if dominio else ("blender", "animacao", "codigo")
        marcas = ",".join("?" * len(d))
        erros = self._ler(f"SELECT COUNT(*) AS n FROM erros WHERE dominio IN ({marcas})", d)[0]["n"]
        rec = self._ler(f"SELECT COUNT(*) AS n, SUM(verificada) AS v FROM receitas WHERE dominio IN ({marcas})", d)[0]
        return {"erros_vistos": erros, "receitas": rec["n"] or 0, "receitas_verificadas": rec["v"] or 0,
                "regras": self.regras(d), "licoes": self.licoes(d, 5)}
