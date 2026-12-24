"""Aprendizado a partir de vídeos: pipeline real, com estados e limitações honestas.

Extrai metadados (ffprobe), áudio (ffmpeg) e quadros quando as ferramentas existem; transcreve com
Whisper se instalado. Sem transcrição nem modelo multimodal, NÃO afirma que "assistiu": informa a
limitação e aceita transcrição/legendas fornecidas pelo usuário. O conhecimento só entra no Brain
depois de revisão humana (`salvar_no_brain`), com fonte e timestamps.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import sqlite3
import subprocess
import threading
import time
import uuid
from pathlib import Path

from .config import pasta_dados

EXTENSOES = (".mp4", ".mkv", ".webm", ".avi", ".mov", ".m4v", ".mpeg", ".mpg", ".wmv", ".flv")

ESTADOS = {
    "recebido": "Recebido",
    "extraindo": "Extraindo áudio/quadros",
    "transcrevendo": "Transcrevendo",
    "analisando": "Analisando",
    "validando": "Aguardando revisão",
    "concluido": "Concluído",
    "falhou": "Falhou",
    "cancelado": "Cancelado",
}

_PROMPT = """Você é um analista de vídeos. Com base na transcrição com timestamps e nas descrições de
quadros abaixo, produza um resumo estruturado e rastreável. Responda SOMENTE com JSON:
{"tema": "...", "resumo": "...", "conceitos": ["..."], "procedimentos": ["passo a passo"],
 "exemplos": ["..."], "glossario": [{"termo": "...", "definicao": "..."}],
 "perguntas": ["..."], "aplicacoes": ["..."], "limitacoes": "o que não foi possível verificar",
 "confianca": 0.0}
Separe o que foi dito/observado do que você inferiu. Cite timestamps quando existirem. Não invente
conteúdo ausente; se um trecho for inaudível, diga isso. Vídeo não é prova automática de verdade.
Transcrição:
%s

Quadros analisados:
%s"""


def _agora() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime())


def _json_de(texto: str) -> dict:
    texto = str(texto or "").strip()
    ini, fim = texto.find("{"), texto.rfind("}")
    if ini >= 0 and fim > ini:
        try:
            d = json.loads(texto[ini:fim + 1])
            return d if isinstance(d, dict) else {}
        except (TypeError, ValueError):
            return {}
    return {}


def _lista(valor, limite: int = 30) -> list[str]:
    if isinstance(valor, str):
        valor = [valor]
    if not isinstance(valor, (list, tuple)):
        return []
    saida = []
    for item in valor:
        s = " ".join(str(item or "").split())[:800]
        if s and s not in saida:
            saida.append(s)
        if len(saida) >= limite:
            break
    return saida


def _segundos_para_texto(s: float) -> str:
    s = max(0, int(float(s or 0)))
    return f"{s // 60:02d}:{s % 60:02d}"


class ErroVideo(Exception):
    def __init__(self, mensagem: str, codigo: int = 400):
        super().__init__(mensagem)
        self.codigo = codigo


class AprendizadoVideo:
    def __init__(self, cfg, rede, chamar=None, transcrever=None, analisar_quadros=None, caminho=None):
        self.cfg = cfg
        self.rede = rede
        self._chamar = chamar
        self._transcrever = transcrever
        self._analisar_quadros = analisar_quadros
        arquivo = caminho or Path(str(cfg.get("videos_arquivo") or "").strip() or (pasta_dados() / "videos.db"))
        self.arquivo = Path(arquivo).expanduser()
        self.arquivo.parent.mkdir(parents=True, exist_ok=True)
        self.pasta = Path(str(cfg.get("videos_pasta") or "").strip() or (pasta_dados() / "videos"))
        self.pasta.mkdir(parents=True, exist_ok=True)
        self._trava = threading.Lock()
        self._parar = threading.Event()
        self._thread: threading.Thread | None = None
        self._atual = ""
        self._criar()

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
                    CREATE TABLE IF NOT EXISTS videos (
                        id TEXT PRIMARY KEY, nome TEXT NOT NULL, arquivo TEXT NOT NULL,
                        tamanho INTEGER NOT NULL DEFAULT 0, duracao REAL NOT NULL DEFAULT 0,
                        formato TEXT NOT NULL DEFAULT '', estado TEXT NOT NULL DEFAULT 'recebido',
                        transcricao TEXT NOT NULL DEFAULT '[]', resumo TEXT NOT NULL DEFAULT '{}',
                        quadros TEXT NOT NULL DEFAULT '[]', erro TEXT NOT NULL DEFAULT '',
                        neuronios TEXT NOT NULL DEFAULT '[]', criado_em TEXT NOT NULL,
                        atualizado_em TEXT NOT NULL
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

    def _item(self, ln: sqlite3.Row, completo: bool = True) -> dict:
        def _j(valor, padrao):
            try:
                return json.loads(valor or "")
            except (TypeError, ValueError):
                return padrao
        item = {"id": ln["id"], "nome": ln["nome"], "arquivo": ln["arquivo"],
                "tamanho": int(ln["tamanho"] or 0), "duracao": float(ln["duracao"] or 0),
                "duracao_texto": _segundos_para_texto(ln["duracao"]), "formato": ln["formato"],
                "estado": ln["estado"], "estado_nome": ESTADOS.get(ln["estado"], ln["estado"]),
                "erro": ln["erro"], "criado_em": ln["criado_em"], "atualizado_em": ln["atualizado_em"],
                "neuronios": _j(ln["neuronios"], []), "quadros": _j(ln["quadros"], [])}
        if completo:
            item["transcricao"] = _j(ln["transcricao"], [])
            item["resumo"] = _j(ln["resumo"], {})
        return item

    # ---------- entrada ----------

    def receber(self, nome: str, dados: bytes) -> dict:
        nome = Path(str(nome or "")).name
        ext = Path(nome).suffix.lower()
        if ext not in EXTENSOES:
            raise ErroVideo("formato não suportado; use " + ", ".join(EXTENSOES))
        if not dados:
            raise ErroVideo("arquivo vazio")
        try:
            max_mb = max(1, min(4096, int(self.cfg.get("mente_video_max_mb", 300) or 300)))
        except (TypeError, ValueError):
            max_mb = 300
        if len(dados) > max_mb * 1024 * 1024:
            raise ErroVideo(f"arquivo maior que o limite de {max_mb} MB")
        id_ = uuid.uuid4().hex[:12]
        seguro = re.sub(r"[^A-Za-z0-9_.-]+", "-", Path(nome).stem)[:60] or "video"
        destino = self.pasta / f"{id_}-{seguro}{ext}"
        destino.write_bytes(dados)
        agora = _agora()
        self._exec("INSERT INTO videos (id,nome,arquivo,tamanho,formato,estado,criado_em,atualizado_em) "
                   "VALUES (?,?,?,?,?,?,?,?)",
                   (id_, nome, str(destino), len(dados), ext.lstrip("."), "recebido", agora, agora))
        return self.obter(id_) or {}

    def metadados(self, arquivo: str) -> dict:
        ffprobe = shutil.which(str(self.cfg.get("ffprobe_caminho") or "") or "ffprobe")
        if not ffprobe:
            return {"ok": False, "duracao": 0, "formato": Path(arquivo).suffix.lstrip("."),
                    "limitacao": "ffprobe não encontrado; metadados limitados ao arquivo"}
        try:
            p = subprocess.run([ffprobe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams",
                                str(arquivo)], capture_output=True, text=True, timeout=60)
            d = json.loads(p.stdout or "{}")
            dur = float((d.get("format") or {}).get("duration") or 0)
            formatos = {(s.get("codec_type"), s.get("codec_name")) for s in (d.get("streams") or [])}
            return {"ok": p.returncode == 0, "duracao": dur, "formato": Path(arquivo).suffix.lstrip("."),
                    "streams": sorted(f"{a}:{b}" for a, b in formatos)}
        except (OSError, subprocess.TimeoutExpired, ValueError) as e:
            return {"ok": False, "duracao": 0, "formato": Path(arquivo).suffix.lstrip("."),
                    "limitacao": f"ffprobe falhou: {type(e).__name__}"}

    # ---------- processamento ----------

    def processar(self, id_: str, transcricao: str = "", quadros_descritos: str = "") -> dict:
        item = self.obter(id_)
        if not item:
            raise ErroVideo("vídeo não encontrado", 404)
        if not str(transcricao or "").strip() and item.get("transcricao"):
            try:
                # transcrição enviada junto com o arquivo: reaproveita sem pedir de novo
                transcricao = "\n".join(f"[{s.get('inicio', '')}] {s.get('texto', '')}"
                                        for s in item["transcricao"] if isinstance(s, dict))
            except (TypeError, ValueError):
                transcricao = ""
        if self._thread and self._thread.is_alive():
            raise ErroVideo("já existe um vídeo em processamento; aguarde ou cancele")
        self._parar.clear()
        self._atual = id_
        self._thread = threading.Thread(target=self._executar, args=(id_, transcricao, quadros_descritos), daemon=True)
        self._thread.start()
        return self.obter(id_) or {}

    def cancelar(self) -> dict:
        self._parar.set()
        if self._atual:
            self._mudar(self._atual, "cancelado")
        return {"ok": True, "video": self._atual}

    def _mudar(self, id_: str, estado: str, erro: str = "") -> None:
        self._exec("UPDATE videos SET estado=?, erro=?, atualizado_em=? WHERE id=?",
                   (estado, str(erro or "")[:1500], _agora(), id_))

    def _executar(self, id_: str, transcricao: str, quadros_descritos: str) -> None:
        item = self.obter(id_)
        if not item:
            return
        arquivo = item["arquivo"]
        limitacoes: list[str] = []
        try:
            self._mudar(id_, "extraindo")
            meta = self.metadados(arquivo)
            if meta.get("limitacao"):
                limitacoes.append(str(meta["limitacao"]))
            self._exec("UPDATE videos SET duracao=?, formato=?, atualizado_em=? WHERE id=?",
                       (float(meta.get("duracao") or 0), str(meta.get("formato") or ""), _agora(), id_))
            if self._parar.is_set():
                return

            # transcrição: fornecida > whisper > limitação honesta
            self._mudar(id_, "transcrevendo")
            segmentos: list[dict] = []
            if str(transcricao or "").strip():
                segmentos = self._segmentos_de_texto(transcricao)
            elif self._transcrever:
                try:
                    segmentos = self._transcrever(arquivo) or []
                except Exception as e:  # noqa: BLE001
                    limitacoes.append(f"transcrição falhou: {type(e).__name__}: {e}")
            if not segmentos:
                audio = self._extrair_audio(arquivo)
                if audio:
                    limitacoes.append("áudio extraído, mas não há transcritor instalado (Whisper/faster-whisper)")
                else:
                    limitacoes.append("não foi possível extrair áudio (ffmpeg ausente ou formato incompatível)")
                limitacoes.append("alternativa: envie a transcrição/legendas junto com o vídeo")
                self._exec("UPDATE videos SET transcricao=?, erro=?, atualizado_em=? WHERE id=?",
                           ("[]", "; ".join(limitacoes), _agora(), id_))
                self._mudar(id_, "falhou", "; ".join(limitacoes))
                return
            self._exec("UPDATE videos SET transcricao=?, atualizado_em=? WHERE id=?",
                       (json.dumps(segmentos, ensure_ascii=False), _agora(), id_))
            if self._parar.is_set():
                return

            # quadros: extrai de verdade; só "analisa" se houver capacidade
            self._mudar(id_, "analisando")
            quadros = self._extrair_quadros(arquivo, float(meta.get("duracao") or 0))
            descricoes = str(quadros_descritos or "").strip()
            if quadros and not descricoes and self._analisar_quadros:
                try:
                    descricoes = str(self._analisar_quadros(quadros) or "")
                except Exception as e:  # noqa: BLE001
                    limitacoes.append(f"análise de quadros falhou: {type(e).__name__}")
            if quadros and not descricoes:
                limitacoes.append("quadros extraídos, mas nenhum modelo multimodal analisou as imagens")
            self._exec("UPDATE videos SET quadros=?, atualizado_em=? WHERE id=?",
                       (json.dumps([{"caminho": q, "analisado": bool(descricoes)} for q in quadros],
                                   ensure_ascii=False), _agora(), id_))

            # síntese
            resumo: dict = {}
            texto_ts = "\n".join(f"[{s.get('inicio', '')}] {s.get('texto', '')}" for s in segmentos[:400])
            if self._chamar:
                try:
                    resumo = _json_de(self._chamar(_PROMPT % (texto_ts[:16000], descricoes[:6000]), 300))
                except Exception as e:  # noqa: BLE001
                    limitacoes.append(f"síntese falhou: {type(e).__name__}: {e}")
            if not resumo:
                resumo = {"tema": item["nome"], "resumo": "Transcrição registrada sem síntese automática.",
                          "conceitos": [], "procedimentos": [], "exemplos": [], "glossario": [],
                          "perguntas": [], "aplicacoes": [],
                          "limitacoes": "sem modelo disponível para sintetizar; revise a transcrição",
                          "confianca": 0.3}
            if resumo.get("limitacoes"):
                limitacoes.append(str(resumo["limitacoes"]))
            resumo["limitacoes"] = "; ".join(limitacoes)[:1500]
            resumo["timestamps"] = [{"inicio": s.get("inicio", ""), "texto": str(s.get("texto", ""))[:200]}
                                    for s in segmentos[:40]]
            resumo["validado_externamente"] = False
            self._exec("UPDATE videos SET resumo=?, estado='validando', erro=?, atualizado_em=? WHERE id=?",
                       (json.dumps(resumo, ensure_ascii=False), "; ".join(limitacoes), _agora(), id_))
        except Exception as e:  # noqa: BLE001
            self._mudar(id_, "falhou", f"{type(e).__name__}: {e}")
        finally:
            self._atual = ""

    @staticmethod
    def _segmentos_de_texto(texto: str) -> list[dict]:
        saida = []
        for linha in str(texto or "").splitlines():
            linha = linha.strip()
            if not linha:
                continue
            m = re.match(r"^\[?(\d{1,2}:\d{2}(?::\d{2})?)\]?\s*(.*)$", linha)
            if m:
                saida.append({"inicio": m.group(1), "texto": m.group(2)[:2000]})
            else:
                saida.append({"inicio": "", "texto": linha[:2000]})
        return saida[:2000]

    def _ffmpeg(self) -> str:
        return shutil.which(str(self.cfg.get("ffmpeg_caminho") or "") or "ffmpeg") or ""

    def _extrair_audio(self, arquivo: str) -> str:
        ff = self._ffmpeg()
        if not ff:
            return ""
        destino = Path(arquivo).with_suffix(".wav")
        try:
            p = subprocess.run([ff, "-y", "-v", "error", "-i", str(arquivo), "-vn", "-ac", "1", "-ar", "16000",
                                "-c:a", "pcm_s16le", str(destino)], capture_output=True, timeout=300)
            return str(destino) if p.returncode == 0 and destino.is_file() else ""
        except (OSError, subprocess.TimeoutExpired):
            return ""

    def _extrair_quadros(self, arquivo: str, duracao: float) -> list[str]:
        ff = self._ffmpeg()
        if not ff or duracao <= 0:
            return []
        try:
            maximo = max(1, min(12, int(self.cfg.get("mente_video_quadros", 6) or 6)))
            intervalo = max(5.0, float(self.cfg.get("mente_video_intervalo_s", 60) or 60))
        except (TypeError, ValueError):
            maximo, intervalo = 6, 60.0
        pasta = Path(arquivo).parent / (Path(arquivo).stem + "-quadros")
        pasta.mkdir(parents=True, exist_ok=True)
        saida = []
        for i in range(maximo):
            t = min(duracao - 0.5, i * intervalo + 1.0)
            if t <= 0:
                break
            alvo = pasta / f"quadro-{i + 1:02d}.jpg"
            try:
                p = subprocess.run([ff, "-y", "-v", "error", "-ss", f"{t:.1f}", "-i", str(arquivo),
                                    "-frames:v", "1", "-vf", "scale=640:-1", str(alvo)],
                                   capture_output=True, timeout=60)
                if p.returncode == 0 and alvo.is_file():
                    saida.append(str(alvo))
            except (OSError, subprocess.TimeoutExpired):
                continue
        return saida

    # ---------- revisão e Brain ----------

    def salvar_no_brain(self, id_: str, aprovado: bool = True) -> dict:
        item = self.obter(id_)
        if not item:
            raise ErroVideo("vídeo não encontrado", 404)
        if item["estado"] not in ("validando", "concluido"):
            raise ErroVideo("o vídeo ainda não terminou a análise")
        if not aprovado:
            self._exec("UPDATE videos SET estado='cancelado', atualizado_em=? WHERE id=?", (_agora(), id_))
            return {"ok": True, "salvo": False}
        r = item["resumo"] or {}
        fonte = f"vídeo: {item['nome']}"
        trechos = "; ".join(f"{t.get('inicio')} {t.get('texto', '')[:80]}" for t in (r.get("timestamps") or [])[:6])
        neuronio = self.rede.ingerir({
            "titulo": f"Vídeo: {str(r.get('tema') or item['nome'])[:140]}",
            "descricao": "conhecimento extraído de vídeo, com timestamps e limitações",
            "categoria": "procedural" if r.get("procedimentos") else "semantica",
            "area": "vídeo / " + str(r.get("tema") or item["nome"])[:100],
            "conteudo": (str(r.get("resumo") or "") + "\n\nConceitos: " + ", ".join(_lista(r.get("conceitos"))) +
                         "\n\nProcedimentos: " + " | ".join(_lista(r.get("procedimentos"))) +
                         "\n\nTrechos: " + trechos)[:20000],
            "exemplos": _lista(r.get("exemplos")),
            "procedimento": " | ".join(_lista(r.get("procedimentos"))),
            "fontes": [fonte + (f" @ {t.get('inicio')}" if t.get("inicio") else "")
                       for t in (r.get("timestamps") or [])[:8]] or [fonte],
            "origem": "vídeo",
            "confianca": max(0.2, min(0.8, float(r.get("confianca") or 0.4))),
            "estado": "validado" if r.get("validado_externamente") else "pesquisado",
            "tags": ["vídeo"] + _lista(r.get("conceitos"), 8),
            "limitacoes": str(r.get("limitacoes") or "estudado, ainda não validado por fonte independente")[:1500],
        })
        ids = list(item["neuronios"]) + [neuronio["id"]]
        self._exec("UPDATE videos SET neuronios=?, estado='concluido', atualizado_em=? WHERE id=?",
                   (json.dumps(sorted(set(ids)), ensure_ascii=False), _agora(), id_))
        return {"ok": True, "salvo": True, "neuronio": neuronio}

    def apagar(self, id_: str, apagar_arquivo: bool = True) -> bool:
        item = self.obter(id_)
        if not item:
            return False
        if apagar_arquivo:
            for caminho in [item["arquivo"]] + [q.get("caminho", "") for q in item.get("quadros") or []]:
                try:
                    if caminho and Path(caminho).is_file():
                        Path(caminho).unlink()
                except OSError:
                    pass
            for extra in Path(item["arquivo"]).parent.glob(Path(item["arquivo"]).stem + "*.wav"):
                try:
                    extra.unlink()
                except OSError:
                    pass
        self._exec("DELETE FROM videos WHERE id=?", (id_,))
        return True

    def obter(self, id_: str) -> dict | None:
        linhas = self._exec("SELECT * FROM videos WHERE id=?", (str(id_),), True)
        return self._item(linhas[0]) if linhas else None

    def listar(self, limite: int = 40) -> dict:
        linhas = self._exec("SELECT * FROM videos ORDER BY criado_em DESC LIMIT ?",
                            (max(1, min(int(limite or 40), 100)),), True)
        return {"itens": [self._item(ln, completo=False) for ln in linhas], "estados": ESTADOS,
                "atual": self._atual, "pasta": str(self.pasta),
                "ffmpeg": bool(self._ffmpeg()), "transcritor": bool(self._transcrever),
                "modelo": bool(self._chamar)}


def transcrever_whisper(cfg):
    """Transcritor real, usado só quando o usuário pede. Devolve segmentos com timestamps.

    Tenta faster-whisper (mais leve) e depois openai-whisper. Se nenhum estiver instalado,
    devolve None — a interface mostra "transcritor: não" em vez de prometer o que não existe.
    """
    if importlib.util.find_spec("faster_whisper") is None and importlib.util.find_spec("whisper") is None:
        return None
    modelo = str(cfg.get("mente_video_whisper_modelo", "base") or "base")

    def transcrever(arquivo: str) -> list[dict]:
        try:
            from faster_whisper import WhisperModel  # type: ignore
            w = WhisperModel(modelo, device="cpu", compute_type="int8")
            segmentos, _ = w.transcribe(str(arquivo), language="pt", vad_filter=True)
            return [{"inicio": _segundos_para_texto(s.start), "texto": str(s.text or "").strip()[:2000]}
                    for s in segmentos if str(s.text or "").strip()][:4000]
        except ImportError:
            pass
        try:
            import whisper  # type: ignore
            w = whisper.load_model(modelo)
            r = w.transcribe(str(arquivo), language="pt", fp16=False)
            return [{"inicio": _segundos_para_texto(s.get("start", 0)), "texto": str(s.get("text") or "").strip()[:2000]}
                    for s in (r.get("segments") or []) if str(s.get("text") or "").strip()][:4000]
        except ImportError as e:
            raise ErroVideo("transcrição indisponível: instale faster-whisper ou openai-whisper, "
                            "ou envie a transcrição/legendas junto com o vídeo") from e

    return transcrever
