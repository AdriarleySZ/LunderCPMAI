"""Motor de aprendizado autônomo: planejar → pesquisar → estudar → experimentar → validar → registrar.

Cada etapa grava evidência real. Sem LLM ou sem sandbox autorizado, o estudo NÃO inventa validação:
ele registra o que foi apenas pesquisado e a limitação. O conhecimento vai para a rede de neurônios
do Brain com fontes, confiança, estado e limitações.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path

from .config import pasta_dados

ESTADOS = {
    "planejado": "Planejado",
    "pesquisando": "Pesquisando",
    "experimentando": "Experimentando",
    "validando": "Validando",
    "concluido": "Concluído",
    "interrompido": "Interrompido",
    "falhou": "Falhou",
}

PASSOS = ["avaliar", "pesquisar", "estudar", "experimentar", "validar", "registrar", "reuso"]

_PROMPT_PLANO = """Você é um pesquisador. Planeje um estudo curto e verificável sobre o tema abaixo.
Responda SOMENTE com JSON: {"habilidades": ["..."], "criterios": ["..."], "focos": ["..."]}
Regras: 3 a 6 habilidades; critérios observáveis; nada de promessas; português do Brasil.
Tema: %s
Objetivo: %s"""

_PROMPT_ESTUDO = """Você é um pesquisador técnico. Com base APENAS nas fontes abaixo, produza um resumo
estruturado e honesto. Responda SOMENTE com JSON:
{"fatos": ["..."], "hipoteses": ["..."], "procedimento": "passo a passo", "exemplos": ["..."],
 "limitacoes": "o que não foi verificado", "confianca": 0.0}
Não invente resultados. Separe fato de hipótese. Se as fontes não bastarem, diga isso em limitacoes.
Tema: %s
Fontes:
%s"""

_PROMPT_EXPERIMENTO = """Proponha UM experimento mínimo em Python para testar a afirmação abaixo.
Responda SOMENTE com JSON: {"codigo": "código Python completo", "esperado": "texto que deve aparecer na saída"}
O código deve usar só a biblioteca padrão, não acessar rede, não apagar arquivos e rodar em menos de 20s.
Afirmação: %s
Conhecimento: %s"""

_PROMPT_REUSO = """Crie UMA tarefa nova e UM teste executável em Python que comprove se o conhecimento
abaixo foi realmente reutilizado. Responda SOMENTE com JSON:
{"tarefa": "...", "codigo": "teste Python completo que imprime OK_REUSO em caso de sucesso"}
O teste usa só biblioteca padrão, sem rede e sem arquivos externos. Tema: %s
Conhecimento: %s"""


def _agora() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime())


def _json_de(texto: str) -> dict:
    texto = str(texto or "").strip()
    if not texto:
        return {}
    cercas = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", texto, re.S)
    if cercas:
        texto = cercas.group(1)
    else:
        ini, fim = texto.find("{"), texto.rfind("}")
        if ini >= 0 and fim > ini:
            texto = texto[ini:fim + 1]
    try:
        d = json.loads(texto)
        return d if isinstance(d, dict) else {}
    except (TypeError, ValueError):
        return {}


def _lista(valor, limite: int = 20) -> list[str]:
    if isinstance(valor, str):
        valor = [valor]
    if not isinstance(valor, (list, tuple)):
        return []
    saida = []
    for item in valor:
        s = " ".join(str(item or "").split())[:600]
        if s and s not in saida:
            saida.append(s)
        if len(saida) >= limite:
            break
    return saida


def _python_do_sandbox() -> list[str] | None:
    """Comando base para rodar o experimento em Python.

    No código-fonte, ``sys.executable`` é o próprio Python. No .exe do PyInstaller ele é o
    LunderCode.exe e NÃO serve para executar um script; nesse caso procuramos um Python real.
    Sem nenhum Python, devolvemos None — o estudo registra a limitação em vez de fingir.
    """
    if not getattr(sys, "frozen", False):
        return [sys.executable, "-I"]
    candidato = os.environ.get("LUNDERCODE_PYTHON", "").strip().strip('"')
    if candidato:
        caminho = Path(candidato).expanduser()
        if caminho.is_file():
            return [str(caminho), "-I"]
    if os.name == "nt":
        py = shutil.which("py")
        if py:
            return [py, "-3", "-I"]
    for nome in ("python", "python3"):
        caminho = shutil.which(nome)
        if caminho:
            return [caminho, "-I"]
    return None


def rodar_python(codigo: str, timeout: float = 25.0) -> dict:
    """Executa em pasta temporária, sem credenciais no ambiente. NÃO isola rede (limitação registrada)."""
    base = _python_do_sandbox()
    if not base:
        return {"ok": False, "codigo": -1,
                "saida": "sandbox indisponível: nenhum Python encontrado. "
                         "Instale o Python ou defina LUNDERCODE_PYTHON com o caminho do python.exe."}
    with tempfile.TemporaryDirectory(prefix="lundercode-estudo-") as tmp:
        arq = Path(tmp) / "experimento.py"
        arq.write_text(str(codigo), encoding="utf-8")
        ambiente = {k: os.environ.get(k, "") for k in ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP")}
        ambiente.update({"PYTHONIOENCODING": "utf-8", "PYTHONHASHSEED": "0", "PYTHONDONTWRITEBYTECODE": "1"})
        try:
            p = subprocess.run([*base, str(arq)], cwd=tmp, env=ambiente,
                               capture_output=True, text=True, timeout=max(1.0, float(timeout)))
        except subprocess.TimeoutExpired:
            return {"ok": False, "codigo": -1, "saida": f"tempo esgotado ({timeout:.0f}s)"}
        except OSError as e:
            return {"ok": False, "codigo": -1, "saida": f"não consegui executar: {e}"}
        saida = (p.stdout or "") + (("\n" + p.stderr) if p.stderr else "")
        return {"ok": p.returncode == 0, "codigo": p.returncode, "saida": saida.strip()[-6000:]}


class ErroEstudo(Exception):
    def __init__(self, mensagem: str, codigo: int = 400):
        super().__init__(mensagem)
        self.codigo = codigo


class MotorEstudo:
    def __init__(self, cfg, rede, curiosidade, pesquisar=None, chamar=None, executar=None, caminho=None):
        self.cfg = cfg
        self.rede = rede
        self.curiosidade = curiosidade
        self._pesquisar = pesquisar
        self._chamar = chamar
        self._rodar_codigo = executar or rodar_python
        arquivo = caminho or Path(str(cfg.get("estudos_arquivo") or "").strip() or (pasta_dados() / "estudos.db"))
        self.arquivo = Path(arquivo).expanduser()
        self.arquivo.parent.mkdir(parents=True, exist_ok=True)
        self._trava = threading.Lock()
        self._iniciar_lock = threading.Lock()
        self._parar = threading.Event()
        self._thread: threading.Thread | None = None
        self._atual = ""
        self._criar()

    # ---------- banco ----------

    def _conectar(self) -> sqlite3.Connection:
        con = sqlite3.connect(str(self.arquivo), timeout=12)
        con.row_factory = sqlite3.Row
        return con

    def _criar(self) -> None:
        with self._trava:
            con = self._conectar()
            try:
                con.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS estudos (
                        id TEXT PRIMARY KEY, tema TEXT NOT NULL, objetivo TEXT NOT NULL DEFAULT '',
                        estado TEXT NOT NULL DEFAULT 'planejado', plano TEXT NOT NULL DEFAULT '{}',
                        resultado TEXT NOT NULL DEFAULT '{}', oportunidade TEXT NOT NULL DEFAULT '',
                        criado_em TEXT NOT NULL, atualizado_em TEXT NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS passos (
                        id INTEGER PRIMARY KEY AUTOINCREMENT, estudo_id TEXT NOT NULL, ordem INTEGER NOT NULL,
                        tipo TEXT NOT NULL, titulo TEXT NOT NULL, estado TEXT NOT NULL DEFAULT 'pendente',
                        evidencia TEXT NOT NULL DEFAULT '', limitacao TEXT NOT NULL DEFAULT '',
                        iniciado_em TEXT NOT NULL DEFAULT '', concluido_em TEXT NOT NULL DEFAULT ''
                    );
                    CREATE INDEX IF NOT EXISTS idx_passos_estudo ON passos(estudo_id, ordem);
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

    # ---------- limites ----------

    def _limite_chamadas(self) -> int:
        try:
            bruto = self.cfg.get("mente_estudo_limite_chamadas", 12)
            return max(0, min(60, int(12 if bruto is None or str(bruto).strip() == "" else bruto)))
        except (TypeError, ValueError):
            return 12

    def _timeout(self) -> float:
        try:
            return max(30.0, min(1800.0, float(self.cfg.get("mente_estudo_timeout_s", 300) or 300)))
        except (TypeError, ValueError):
            return 300.0

    def _sandbox_autorizado(self) -> bool:
        return bool(self.cfg.get("mente_estudo_sandbox", False))

    # ---------- planejamento ----------

    def planejar(self, tema: str, objetivo: str = "", oportunidade: str = "") -> dict:
        tema = " ".join(str(tema or "").split())[:300]
        if len(tema) < 4:
            raise ErroEstudo("diga o tema que quer aprender")
        objetivo = " ".join(str(objetivo or "").split())[:600]
        plano = {"habilidades": [], "criterios": [
            "explicar o conceito com palavras próprias",
            "produzir um exemplo executável quando o tema permitir",
            "registrar fontes e limitações",
        ], "focos": [tema], "origem_plano": "política padrão"}
        if self._chamar:
            try:
                r = self._chamar(_PROMPT_PLANO % (tema, objetivo or tema), self._timeout())
                d = _json_de(r)
                if d:
                    plano.update({"habilidades": _lista(d.get("habilidades")), "criterios":
                                  _lista(d.get("criterios")) or plano["criterios"],
                                  "focos": _lista(d.get("focos")) or [tema], "origem_plano": "modelo"})
            except Exception as e:  # noqa: BLE001 — plano padrão continua válido
                plano["aviso"] = f"planejamento automático indisponível: {type(e).__name__}"
        id_ = uuid.uuid4().hex[:12]
        agora = _agora()
        self._exec("INSERT INTO estudos (id,tema,objetivo,estado,plano,oportunidade,criado_em,atualizado_em) "
                   "VALUES (?,?,?,?,?,?,?,?)",
                   (id_, tema, objetivo, "planejado", json.dumps(plano, ensure_ascii=False),
                    str(oportunidade or ""), agora, agora))
        titulos = {
            "avaliar": "Avaliar o que já sabemos",
            "pesquisar": "Pesquisar fontes atuais",
            "estudar": "Sintetizar fatos, hipóteses e procedimento",
            "experimentar": "Executar um experimento mínimo",
            "validar": "Validar com evidência",
            "registrar": "Registrar na rede de neurônios",
            "reuso": "Testar reutilização em tarefa nova",
        }
        for i, tipo in enumerate(PASSOS, 1):
            self._exec("INSERT INTO passos (estudo_id,ordem,tipo,titulo) VALUES (?,?,?,?)",
                       (id_, i, tipo, titulos[tipo]))
        return self.obter(id_) or {}

    def obter(self, id_: str) -> dict | None:
        linhas = self._exec("SELECT * FROM estudos WHERE id=?", (str(id_),), True)
        if not linhas:
            return None
        ln = linhas[0]
        try:
            plano = json.loads(ln["plano"] or "{}")
        except (TypeError, ValueError):
            plano = {}
        try:
            resultado = json.loads(ln["resultado"] or "{}")
        except (TypeError, ValueError):
            resultado = {}
        passos = [{"id": p["id"], "ordem": p["ordem"], "tipo": p["tipo"], "titulo": p["titulo"],
                   "estado": p["estado"], "evidencia": p["evidencia"], "limitacao": p["limitacao"],
                   "iniciado_em": p["iniciado_em"], "concluido_em": p["concluido_em"]}
                  for p in self._exec("SELECT * FROM passos WHERE estudo_id=? ORDER BY ordem", (ln["id"],), True)]
        return {"id": ln["id"], "tema": ln["tema"], "objetivo": ln["objetivo"], "estado": ln["estado"],
                "estado_nome": ESTADOS.get(ln["estado"], ln["estado"]), "plano": plano,
                "resultado": resultado, "oportunidade": ln["oportunidade"],
                "criado_em": ln["criado_em"], "atualizado_em": ln["atualizado_em"], "passos": passos}

    def listar(self, limite: int = 40) -> dict:
        linhas = self._exec("SELECT * FROM estudos ORDER BY criado_em DESC LIMIT ?",
                            (max(1, min(int(limite or 40), 100)),), True)
        itens = []
        for ln in linhas:
            itens.append({"id": ln["id"], "tema": ln["tema"], "estado": ln["estado"],
                          "estado_nome": ESTADOS.get(ln["estado"], ln["estado"]),
                          "criado_em": ln["criado_em"], "atualizado_em": ln["atualizado_em"]})
        return {"itens": itens, "estados": ESTADOS, "atual": self._atual,
                "sandbox": self._sandbox_autorizado(),
                "modelo_disponivel": bool(self._chamar),
                "pesquisa_disponivel": bool(self._pesquisar)}

    # ---------- execução ----------

    def iniciar(self, tema: str, objetivo: str = "", oportunidade: str = "") -> dict:
        # A reserva é feita sob lock: duas requisições HTTP simultâneas não podem
        # iniciar dois estudos antes de a primeira thread aparecer como ativa.
        with self._iniciar_lock:
            if self._thread and self._thread.is_alive():
                raise ErroEstudo("já existe um estudo em andamento; aguarde ou interrompa")
            estudo = self.planejar(tema, objetivo, oportunidade)
            self._parar.clear()
            self._atual = estudo["id"]
            self._thread = threading.Thread(target=self._executar, args=(estudo["id"],), daemon=True)
            self._thread.start()
            return estudo

    def parar(self) -> dict:
        self._parar.set()
        if self._atual:
            self._mudar(self._atual, "interrompido")
        return {"ok": True, "estudo": self._atual}

    def _mudar(self, id_: str, estado: str) -> None:
        self._exec("UPDATE estudos SET estado=?, atualizado_em=? WHERE id=?", (estado, _agora(), id_))

    def _passo(self, estudo_id: str, tipo: str, estado: str, evidencia: str = "", limitacao: str = "") -> None:
        campos = {"estado": estado, "evidencia": str(evidencia)[:4000], "limitacao": str(limitacao)[:1500]}
        if estado == "em_andamento":
            campos["iniciado_em"] = _agora()
        if estado in ("concluido", "pulado", "falhou"):
            campos["concluido_em"] = _agora()
        sets = ",".join(f"{k}=?" for k in campos)
        self._exec(f"UPDATE passos SET {sets} WHERE estudo_id=? AND tipo=?",
                   (*campos.values(), estudo_id, tipo))

    def _executar(self, id_: str) -> None:
        estudo = self.obter(id_)
        if not estudo:
            return
        tema, objetivo = estudo["tema"], estudo["objetivo"]
        fontes: list[dict] = []
        notas: dict = {}
        experimento: dict = {}
        reuso: dict = {}
        limitacoes: list[str] = []
        chamadas = 0
        try:
            # 1. avaliar o que já sabemos
            self._passo(id_, "avaliar", "em_andamento")
            ctx = self.rede.contexto(tema, limite=6, incluir_pesquisados=True)
            conhecidos = ctx.get("usados") or []
            self._passo(id_, "avaliar", "concluido",
                        f"{len(conhecidos)} conhecimento(s) recuperado(s) da rede" +
                        (": " + ", ".join(c["titulo"] for c in conhecidos[:6]) if conhecidos else ""))
            if self._parar.is_set():
                return

            # 2. pesquisar
            self._mudar(id_, "pesquisando")
            self._passo(id_, "pesquisar", "em_andamento")
            if self._pesquisar:
                try:
                    r = self._pesquisar(tema)
                    if isinstance(r, dict):
                        fontes = [f for f in (r.get("fontes") or []) if isinstance(f, dict)]
                        if r.get("erro"):
                            limitacoes.append(str(r["erro"]))
                    elif isinstance(r, str):
                        fontes = [{"titulo": "resultado de pesquisa", "url": "", "trecho": r[:1200]}]
                except Exception as e:  # noqa: BLE001
                    limitacoes.append(f"pesquisa falhou: {type(e).__name__}: {e}")
            else:
                limitacoes.append("pesquisa na internet desligada nesta instalação")
            self._passo(id_, "pesquisar", "concluido",
                        f"{len(fontes)} fonte(s)" + (": " + "; ".join(f.get("url") or f.get("titulo", "")
                                                                      for f in fontes[:6]) if fontes else ""),
                        "; ".join(limitacoes))
            if self._parar.is_set():
                return

            # 3. estudar (síntese só com modelo; sem modelo, registra as fontes sem inventar)
            self._passo(id_, "estudar", "em_andamento")
            if self._chamar and fontes and chamadas < self._limite_chamadas():
                try:
                    chamadas += 1
                    texto = "\n".join(f"- {f.get('titulo', '')} | {f.get('url', '')}\n  {f.get('trecho', '')}"
                                      for f in fontes[:8])
                    notas = _json_de(self._chamar(_PROMPT_ESTUDO % (tema, texto), self._timeout()))
                except Exception as e:  # noqa: BLE001
                    limitacoes.append(f"síntese falhou: {type(e).__name__}: {e}")
            if not notas:
                notas = {"fatos": [], "hipoteses": [], "procedimento": "",
                         "exemplos": [], "limitacoes": "sem síntese automática: apenas fontes registradas",
                         "confianca": 0.3}
                limitacoes.append("sem modelo disponível ou sem fontes: conteúdo não foi sintetizado")
            if notas.get("limitacoes"):
                limitacoes.append(str(notas["limitacoes"]))
            self._passo(id_, "estudar", "concluido",
                        f"{len(notas.get('fatos') or [])} fato(s), {len(notas.get('hipoteses') or [])} hipótese(s)",
                        "; ".join(limitacoes))
            if self._parar.is_set():
                return

            # 4. experimentar (só com sandbox autorizado)
            self._mudar(id_, "experimentando")
            self._passo(id_, "experimentar", "em_andamento")
            if not self._sandbox_autorizado():
                limitacoes.append("sandbox de experimentos desligado nos Ajustes")
                self._passo(id_, "experimentar", "pulado", "", "sandbox não autorizado")
            elif not self._chamar:
                limitacoes.append("sem modelo para propor experimento")
                self._passo(id_, "experimentar", "pulado", "", "sem modelo disponível")
            elif chamadas >= self._limite_chamadas():
                limitacoes.append("limite de chamadas do estudo atingido")
                self._passo(id_, "experimentar", "pulado", "", "limite de chamadas")
            else:
                try:
                    chamadas += 1
                    afirmacao = (notas.get("fatos") or [tema])[0]
                    proposta = _json_de(self._chamar(
                        _PROMPT_EXPERIMENTO % (str(afirmacao)[:600], str(notas.get("procedimento") or tema)[:900]),
                        self._timeout()))
                    codigo = str(proposta.get("codigo") or "").strip()
                    if not codigo:
                        raise ErroEstudo("o modelo não devolveu código de experimento")
                    r = self._rodar_codigo(codigo, timeout=30)
                    esperado = str(proposta.get("esperado") or "").strip()
                    ok = bool(r.get("ok")) and (not esperado or esperado.lower() in str(r.get("saida", "")).lower())
                    experimento = {"codigo": codigo[:8000], "esperado": esperado[:600],
                                   "saida": str(r.get("saida") or "")[:4000], "ok": ok}
                    if not ok:
                        limitacoes.append("o experimento não confirmou a afirmação")
                    self._passo(id_, "experimentar", "concluido" if ok else "falhou",
                                f"código executado; saída: {str(r.get('saida') or '')[:400]}",
                                "" if ok else "resultado diferente do esperado")
                except Exception as e:  # noqa: BLE001
                    limitacoes.append(f"experimento não executado: {type(e).__name__}: {e}")
                    self._passo(id_, "experimentar", "falhou", "", str(e)[:500])
            if self._parar.is_set():
                return

            # 5. validar (só com evidência real)
            self._mudar(id_, "validando")
            self._passo(id_, "validar", "em_andamento")
            if experimento.get("ok"):
                estado_neuronio, confianca = "validado", max(0.6, float(notas.get("confianca") or 0.5))
                evidencia = "experimento executado em sandbox com saída compatível com o esperado"
            elif notas.get("fatos") and fontes:
                estado_neuronio, confianca = "pesquisado", min(0.6, float(notas.get("confianca") or 0.4))
                evidencia = f"{len(fontes)} fonte(s) consultada(s); nenhuma validação executável"
            else:
                estado_neuronio, confianca = "pesquisado", 0.3
                evidencia = "apenas fontes registradas; sem síntese nem experimento"
            self._passo(id_, "validar", "concluido", evidencia, "; ".join(limitacoes))
            if self._parar.is_set():
                return

            # 6. registrar no Brain
            self._passo(id_, "registrar", "em_andamento")
            conteudo = self._conteudo(notas, fontes)
            neuronio = self.rede.ingerir({
                "titulo": f"Estudo: {tema[:140]}",
                "descricao": objetivo or f"aprendizado sobre {tema}",
                "categoria": "procedural" if notas.get("procedimento") else "semantica",
                "area": tema[:120],
                "conteudo": conteudo,
                "exemplos": _lista(notas.get("exemplos")) + ([experimento["codigo"]] if experimento.get("codigo") else []),
                "procedimento": str(notas.get("procedimento") or "")[:6000],
                "fontes": [f.get("url") or f.get("titulo", "") for f in fontes] + ["estudo:" + id_],
                "origem": "estudo autônomo",
                "confianca": round(confianca, 2),
                "estado": estado_neuronio,
                "tags": [tema[:60], "estudo", "autônomo"],
                "limitacoes": "; ".join(limitacoes)[:1200],
            })
            self._passo(id_, "registrar", "concluido",
                        f"neurônio {neuronio['id']} ({neuronio.get('acao', 'criada')}) no estado {estado_neuronio}")
            if estudo.get("oportunidade"):
                self.curiosidade.registrar_estudo(estudo["oportunidade"], neuronio["id"])

            # 7. testar reutilização (só com teste objetivo)
            self._passo(id_, "reuso", "em_andamento")
            if not self._sandbox_autorizado():
                self._passo(id_, "reuso", "pulado", "", "sandbox não autorizado")
            elif not self._chamar or chamadas >= self._limite_chamadas():
                self._passo(id_, "reuso", "pulado", "", "sem modelo ou limite de chamadas")
            else:
                try:
                    chamadas += 1
                    proposta = _json_de(self._chamar(
                        _PROMPT_REUSO % (tema, conteudo[:2500]), self._timeout()))
                    codigo = str(proposta.get("codigo") or "").strip()
                    if not codigo:
                        raise ErroEstudo("o modelo não devolveu teste de reutilização")
                    r = self._rodar_codigo(codigo, timeout=30)
                    ok = bool(r.get("ok")) and "OK_REUSO" in str(r.get("saida", ""))
                    reuso = {"tarefa": str(proposta.get("tarefa") or "")[:600], "ok": ok,
                             "saida": str(r.get("saida") or "")[:2000]}
                    self._passo(id_, "reuso", "concluido" if ok else "falhou",
                                "teste de reutilização " + ("passou" if ok else "não passou"),
                                "" if ok else "a habilidade não foi demonstrada em tarefa nova")
                except Exception as e:  # noqa: BLE001
                    self._passo(id_, "reuso", "falhou", "", str(e)[:500])

            resultado = {"fontes": fontes[:20], "notas": notas, "experimento": experimento,
                         "reuso": reuso, "limitacoes": limitacoes, "neuronio": neuronio["id"],
                         "estado_neuronio": estado_neuronio, "confianca": round(confianca, 2),
                         "chamadas": chamadas}
            self._exec("UPDATE estudos SET estado=?, resultado=?, atualizado_em=? WHERE id=?",
                       ("concluido", json.dumps(resultado, ensure_ascii=False), _agora(), id_))
        except Exception as e:  # noqa: BLE001 — registra a falha real, sem esconder
            self._exec("UPDATE estudos SET estado=?, resultado=?, atualizado_em=? WHERE id=?",
                       ("falhou", json.dumps({"erro": f"{type(e).__name__}: {e}",
                                              "limitacoes": limitacoes}, ensure_ascii=False), _agora(), id_))
        finally:
            self._atual = ""

    @staticmethod
    def _conteudo(notas: dict, fontes: list[dict]) -> str:
        partes = []
        fatos = _lista(notas.get("fatos"))
        hipoteses = _lista(notas.get("hipoteses"))
        if fatos:
            partes.append("Fatos (com fonte):\n" + "\n".join(f"- {f}" for f in fatos))
        if hipoteses:
            partes.append("Hipóteses (não verificadas):\n" + "\n".join(f"- {h}" for h in hipoteses))
        if notas.get("procedimento"):
            partes.append("Procedimento:\n" + str(notas["procedimento"])[:6000])
        if fontes:
            partes.append("Fontes consultadas:\n" + "\n".join(
                f"- {f.get('titulo', '')} {f.get('url', '')}".strip() for f in fontes[:12]))
        if not partes:
            partes.append("Estudo sem síntese automática. Fontes e limitações registradas para revisão humana.")
        return "\n\n".join(partes)[:24000]
