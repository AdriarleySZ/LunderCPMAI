"""Ponte segura entre o PC Windows e o celular usado como câmera/segunda tela.

A ponte é opcional. Ela só abre uma porta na rede local quando o usuário pede, usa
pareamento por código temporário, limita mensagens e nunca aceita comandos de shell
vindos do celular. O celular envia apenas posição da mão e o estado de pinça/palma;
quem decide qual painel abrir é a interface do PC.

O canal é HTTP(S) com polling curto. Para o volume desta versão (coordenadas a ~10 Hz)
isso é suficiente e evita uma dependência de WebSocket sem ganho real. O modo HTTPS
é necessário para o navegador do celular liberar a câmera; o certificado é local e
gerado no primeiro uso, com a chave guardada apenas na pasta de dados do usuário.
"""

from __future__ import annotations

import datetime
import hashlib
import ipaddress
import json
import os
import re
import secrets
import shutil
import socket
import ssl
import subprocess
import threading
import time
import uuid
import webbrowser
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

try:  # opcional: só o modo HTTPS precisa disto
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
    TEM_CRIPTO = True
except ImportError:  # pragma: no cover - ambiente sem a dependência
    TEM_CRIPTO = False

MAX_CORPO = 16 * 1024
MAX_SESSOES = 4
TTL_SESSAO = 12 * 60 * 60
TTL_CODIGO = 120
MAX_ACOES_CUSTOM = 20
_ACOES_INTERNAS = (
    {"id": "interno:chat", "nome": "Chat", "icone": "message-circle", "tipo": "interno", "pagina": "chat"},
    {"id": "interno:laboratorio", "nome": "Laboratório", "icone": "flask-conical", "tipo": "interno", "pagina": "laboratorio"},
    {"id": "interno:brain", "nome": "Brain", "icone": "brain", "tipo": "interno", "pagina": "brain"},
    {"id": "interno:terminal", "nome": "Terminal", "icone": "terminal", "tipo": "interno", "pagina": "terminal"},
    {"id": "interno:tradutor", "nome": "Tradutor", "icone": "mic", "tipo": "interno", "pagina": "tradutor"},
    {"id": "interno:painel", "nome": "Painel", "icone": "layout-dashboard", "tipo": "interno", "pagina": "painel"},
    {"id": "interno:ajustes", "nome": "Ajustes", "icone": "sliders-horizontal", "tipo": "interno", "pagina": "ajustes"},
)
_APPS = (
    {"id": "app:navegador", "nome": "Navegador", "icone": "globe", "tipo": "app"},
    {"id": "app:explorador", "nome": "Explorador", "icone": "folder", "tipo": "app"},
    {"id": "app:terminal", "nome": "Terminal do Windows", "icone": "terminal", "tipo": "app"},
    {"id": "app:notepad", "nome": "Bloco de notas", "icone": "file-text", "tipo": "app"},
    {"id": "app:calculadora", "nome": "Calculadora", "icone": "calculator", "tipo": "app"},
    {"id": "app:configuracoes", "nome": "Configurações", "icone": "settings", "tipo": "app"},
)
_ACOES = _ACOES_INTERNAS + _APPS
_ACOES_POR_ID = {a["id"]: a for a in _ACOES}
_RX_ID = re.compile(r"^[a-z0-9][a-z0-9:_-]{0,48}$")
_RX_URI = re.compile(r"^(?:https?://|ms-settings:|mailto:)[^\s<>\"']{0,500}$", re.I)


class ErroCelular(Exception):
    def __init__(self, mensagem: str, codigo: int = 400):
        super().__init__(mensagem)
        self.codigo = int(codigo)


def ip_local() -> str:
    """IP da rede local, sem enviar pacote (o connect UDP só escolhe a rota)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
    except OSError:
        ip = ""
    finally:
        s.close()
    if ip and not ip.startswith("127."):
        return ip
    try:
        for ip in socket.gethostbyname_ex(socket.gethostname())[2]:
            if ip and not ip.startswith("127."):
                return ip
    except OSError:
        pass
    return "127.0.0.1"


def _num(valor, nome: str, minimo: float = 0.0, maximo: float = 1.0) -> float:
    try:
        n = float(valor)
    except (TypeError, ValueError):
        raise ErroCelular(f"{nome} inválido") from None
    if not (minimo <= n <= maximo):
        raise ErroCelular(f"{nome} fora da faixa")
    return n


class PonteCelular:
    def __init__(self, cfg, pasta_web: Path):
        self.cfg = cfg
        self.pasta_web = Path(pasta_web)
        base = Path(getattr(cfg, "arquivo", "") or ".").parent
        self.pasta = base / "celular"
        self._trava = threading.RLock()
        self._servidor = None
        self._thread = None
        self._porta = 0
        self._ip = ip_local()
        self._https = False
        self._aviso = ""
        self._codigo = ""
        self._codigo_exp = 0.0
        self._sessoes: dict[str, dict] = {}
        self._limites: dict[str, deque] = {}
        self._mao: dict | None = None
        self._mao_cond = threading.Condition()   # acorda quem está esperando a próxima amostra (SSE em vez de sondar)
        self.ao_mao = None            # callback opcional (ponteiro do sistema)
        self._objetos: dict[str, dict] = {}
        self._ultimo_ack = ""
        self._ultima_acao = 0.0
        self._log = lambda *_a, **_k: None
        # Living Core: mensagens de voz/texto e estado das tarefas, sem usar câmera ou gestos.
        self.ao_living_estado = None
        self.ao_living_mensagem = None
        self._living_mensagens: dict[str, list[dict]] = {}
        self._living_trava = threading.RLock()
        self._carregar_acoes()

    # ---------- estado e segurança ----------

    def _agora(self) -> float:
        return time.time()

    def _permitir(self, chave: str, maximo: int, janela: float) -> bool:
        agora = self._agora()
        with self._trava:
            fila = self._limites.setdefault(chave, deque())
            while fila and agora - fila[0] > janela:
                fila.popleft()
            if len(fila) >= maximo:
                return False
            fila.append(agora)
            return True

    def _hash_token(self, token: str) -> str:
        return hashlib.sha256(str(token or "").encode("utf-8")).hexdigest()

    def _sessao(self, token: str) -> dict | None:
        chave = self._hash_token(token)
        agora = self._agora()
        with self._trava:
            sess = self._sessoes.get(chave)
            if not sess:
                return None
            if agora - sess["criado"] > TTL_SESSAO:
                self._sessoes.pop(chave, None)
                return None
            sess["ultimo"] = agora
            return sess

    def novo_codigo(self) -> dict:
        codigo = f"{secrets.randbelow(1_000_000):06d}"
        with self._trava:
            self._codigo = codigo
            self._codigo_exp = self._agora() + TTL_CODIGO
        return {"codigo": codigo, "expira_em_s": TTL_CODIGO}

    def parear(self, codigo: str, dispositivo: str = "", ip: str = "") -> dict:
        if not self._permitir("parear:" + (ip or "?"), 8, 60):
            raise ErroCelular("muitas tentativas de pareamento; espere um minuto", 429)
        codigo = str(codigo or "").strip()
        with self._trava:
            valido = bool(self._codigo) and self._agora() <= self._codigo_exp
            certo = valido and secrets.compare_digest(codigo, self._codigo)
            if not certo:
                raise ErroCelular("código inválido ou expirado", 401)
            self._codigo = ""
            self._codigo_exp = 0.0
            if len(self._sessoes) >= MAX_SESSOES:
                mais_velho = min(self._sessoes.items(), key=lambda kv: kv[1]["criado"])
                self._sessoes.pop(mais_velho[0], None)
            token = secrets.token_urlsafe(32)
            self._sessoes[self._hash_token(token)] = {
                "criado": self._agora(), "ultimo": self._agora(),
                "dispositivo": re.sub(r"\s+", " ", str(dispositivo or ""))[:80] or "celular",
                "ip": str(ip or "")[:64],
            }
        return {"ok": True, "token": token, "expira_s": TTL_SESSAO}

    def desconectar(self, token: str) -> dict:
        chave = self._hash_token(token)
        with self._trava:
            self._sessoes.pop(chave, None)
            self._mao = None
        with self._living_trava:
            self._living_mensagens.pop(chave, None)
        return {"ok": True}

    # ---------- Living Core: companheiro por voz e painel de atividade ----------

    def _living_chave(self, token: str) -> str:
        return self._hash_token(token)

    def estado_living(self, token: str) -> dict:
        if not self._sessao(token):
            raise ErroCelular("sessão inválida", 401)
        chave = self._living_chave(token)
        with self._living_trava:
            mensagens = [dict(x) for x in self._living_mensagens.get(chave, [])[-40:]]
        tarefas = {}
        if callable(self.ao_living_estado):
            try:
                tarefas = self.ao_living_estado() or {}
            except Exception:
                tarefas = {"erro": "Não consegui atualizar as atividades do PC."}
        return {"ok": True, "mensagens": mensagens, "tarefas": tarefas}

    def enviar_living_mensagem(self, token: str, texto: str) -> dict:
        if not self._sessao(token):
            raise ErroCelular("sessão inválida", 401)
        chave = self._living_chave(token)
        if not self._permitir("living:" + chave[:16], 12, 60):
            raise ErroCelular("muitas mensagens; aguarde um pouco", 429)
        texto = re.sub(r"\s+", " ", str(texto or "")).strip()
        if not texto or len(texto) > 2000:
            raise ErroCelular("mensagem vazia ou longa demais")
        ident = uuid.uuid4().hex[:12]
        item = {"id": ident, "role": "user", "texto": texto, "estado": "enviado", "criado": self._agora()}
        with self._living_trava:
            fila = self._living_mensagens.setdefault(chave, [])
            fila.append(item)
            del fila[:-40]
        th = threading.Thread(target=self._processar_living, args=(chave, ident, texto),
                              daemon=True, name="lundercode-living-" + ident)
        th.start()
        return {"ok": True, "id": ident}

    def _processar_living(self, chave: str, ident: str, texto: str) -> None:
        try:
            with self._living_trava:
                historico = [dict(x) for x in self._living_mensagens.get(chave, [])[-12:]]
            if not callable(self.ao_living_mensagem):
                resposta = "A comunicação com o núcleo do LunderCode ainda não está configurada no PC."
            else:
                resposta = self.ao_living_mensagem(texto, historico)
            if isinstance(resposta, dict):
                extra = resposta
                resposta = str(extra.get("texto") or extra.get("resposta") or "Concluído.")
            else:
                extra = {}
                resposta = str(resposta or "Não recebi uma resposta do LunderCode.")
            saida = {"id": "resp-" + ident, "role": "assistant", "texto": resposta[:5000],
                     "estado": "concluido", "criado": self._agora()}
            if extra.get("tarefa_id"):
                saida["tarefa_id"] = str(extra["tarefa_id"])
            with self._living_trava:
                fila = self._living_mensagens.setdefault(chave, [])
                for item in fila:
                    if item.get("id") == ident:
                        item["estado"] = "concluido"
                        break
                fila.append(saida)
                del fila[:-40]
        except Exception as exc:
            with self._living_trava:
                fila = self._living_mensagens.setdefault(chave, [])
                for item in fila:
                    if item.get("id") == ident:
                        item["estado"] = "erro"
                        break
                fila.append({"id": "erro-" + ident, "role": "assistant",
                             "texto": "Não consegui concluir: " + str(exc)[:500],
                             "estado": "erro", "criado": self._agora()})
                del fila[:-40]

    # ---------- entrada do celular ----------

    def receber_mao(self, token: str, dados: dict) -> dict:
        sess = self._sessao(token)
        if not sess:
            raise ErroCelular("sessão inválida", 401)
        if not self._permitir("mao:" + self._hash_token(token)[:16], 100, 1.0):
            raise ErroCelular("mensagens demais; reduza a taxa do celular", 429)
        if not isinstance(dados, dict):
            raise ErroCelular("mensagem inválida")
        x = _num(dados.get("x"), "x")
        y = _num(dados.get("y"), "y")
        confianca = _num(dados.get("confianca", 1), "confianca")
        pinca = dados.get("pinca") is True
        aberta = dados.get("aberta") is True
        rolar = dados.get("rolar") is True       # gesto dedicado (punho fechado ou dois dedos): só rola, nunca arrasta
        ativa = dados.get("ativa") is not False
        with self._trava:
            self._mao = {"x": round(x, 4), "y": round(y, 4), "pinca": pinca,
                         "aberta": aberta, "rolar": rolar, "confianca": round(confianca, 3),
                         "ativa": ativa, "ts": self._agora()}
            amostra = dict(self._mao)
        with self._mao_cond:
            self._mao_cond.notify_all()
        if self.ao_mao:
            try:
                self.ao_mao(amostra)
            except Exception:  # noqa: BLE001
                pass
        return {"ok": True, "ts": amostra["ts"]}

    def ponteiro(self) -> dict:
        """Só a mão, bem leve: fica disponível tanto por sondagem (fallback) quanto por push (SSE)."""
        with self._trava:
            mao = dict(self._mao) if self._mao else None
        if mao:
            mao["idade_ms"] = int(max(0.0, self._agora() - mao["ts"]) * 1000)
            mao["ativa"] = bool(mao.get("ativa", True)) and mao["idade_ms"] <= 1200
        return {"mao": mao}

    def aguardar_mao(self, timeout: float = 1.0) -> dict | None:
        """Espera a próxima amostra chegar do celular (sem sondar); devolve None no timeout (vira batimento no SSE)."""
        with self._mao_cond:
            if not self._mao_cond.wait(timeout):
                return None
        return self.ponteiro()

    def calibrar(self, token: str, dados: dict) -> dict:
        """Salva a área da câmera calibrada para esta pessoa (botão "Calibrar mão" no celular).

        Troca a margem fixa (0.12 de cada lado) pelos limites realmente alcançados pela mão dela,
        usados tanto pelo cursor da LunderCode quanto pelo controle do mouse do Windows.
        """
        sess = self._sessao(token)
        if not sess:
            raise ErroCelular("sessão inválida", 401)
        if not isinstance(dados, dict):
            raise ErroCelular("mensagem inválida")
        try:
            x0, x1 = float(dados.get("x0")), float(dados.get("x1"))
            y0, y1 = float(dados.get("y0")), float(dados.get("y1"))
        except (TypeError, ValueError):
            raise ErroCelular("calibração inválida") from None
        if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1 and x1 - x0 >= 0.05 and y1 - y0 >= 0.05):
            raise ErroCelular("calibração fora da faixa esperada (mostre mais amplitude com a mão)")
        self.cfg.atualizar({"holo_calib_x0": x0, "holo_calib_x1": x1,
                            "holo_calib_y0": y0, "holo_calib_y1": y1})
        return {"ok": True}

    def objetos_pendentes(self, token: str) -> dict:
        if not self._sessao(token):
            raise ErroCelular("sessão inválida", 401)
        with self._trava:
            objetos = list(self._objetos.values())
        return {"ok": True, "objetos": objetos}

    def confirmar_objeto(self, token: str, objeto_id: str) -> dict:
        if not self._sessao(token):
            raise ErroCelular("sessão inválida", 401)
        with self._trava:
            existia = self._objetos.pop(str(objeto_id or ""), None) is not None
            if existia:
                self._ultimo_ack = str(objeto_id)
        return {"ok": existia}

    # ---------- ações do PC ----------

    def _carregar_acoes(self) -> None:
        self._acoes_custom: list[dict] = []
        caminho = self.pasta / "acoes.json"
        try:
            lista = json.loads(caminho.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if not isinstance(lista, list):
            return
        for item in lista[:MAX_ACOES_CUSTOM]:
            try:
                self._acoes_custom.append(self._validar_acao(item))
            except ErroCelular:
                continue

    def _validar_acao(self, item) -> dict:
        if not isinstance(item, dict):
            raise ErroCelular("ação inválida")
        ident = str(item.get("id") or "").strip().lower()
        if not ident.startswith("custom:") or not _RX_ID.fullmatch(ident):
            raise ErroCelular("id de ação inválido")
        nome = re.sub(r"\s+", " ", str(item.get("nome") or "")).strip()
        if not nome or len(nome) > 60:
            raise ErroCelular("nome da ação inválido")
        tipo = str(item.get("tipo") or "app").strip().lower()
        if tipo not in ("app", "uri"):
            raise ErroCelular("tipo da ação inválido")
        sensivel = bool(item.get("sensivel"))
        if tipo == "uri":
            caminho = str(item.get("caminho") or "").strip()
            if not _RX_URI.fullmatch(caminho):
                raise ErroCelular("endereço da ação inválido")
            return {"id": ident, "nome": nome, "icone": "link", "tipo": "uri",
                    "caminho": caminho, "sensivel": sensivel, "custom": True}
        caminho = str(item.get("caminho") or "").strip()
        p = Path(caminho)
        if not p.is_absolute() or not p.is_file() or p.is_symlink():
            raise ErroCelular("o aplicativo precisa ser um arquivo existente")
        args = item.get("args") or []
        if not isinstance(args, list) or len(args) > 8:
            raise ErroCelular("argumentos inválidos")
        args = [str(a) for a in args]
        if any(len(a) > 200 or any(ord(c) < 32 for c in a) for a in args):
            raise ErroCelular("argumentos inválidos")
        return {"id": ident, "nome": nome, "icone": "app-window", "tipo": "app",
                "caminho": str(p), "args": args, "sensivel": sensivel, "custom": True}

    def salvar_acoes(self, lista) -> dict:
        if not isinstance(lista, list) or len(lista) > MAX_ACOES_CUSTOM:
            raise ErroCelular("lista de ações inválida")
        validadas = [self._validar_acao(x) for x in lista]
        ids = [x["id"] for x in validadas]
        if len(ids) != len(set(ids)):
            raise ErroCelular("há ações com o mesmo id")
        self.pasta.mkdir(parents=True, exist_ok=True)
        alvo = self.pasta / "acoes.json"
        tmp = alvo.with_suffix(".tmp")
        tmp.write_text(json.dumps(validadas, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, alvo)
        with self._trava:
            self._acoes_custom = validadas
        return {"ok": True, "acoes": self.acoes()}

    def acoes(self) -> list[dict]:
        with self._trava:
            custom = list(self._acoes_custom)
        return [dict(a) for a in _ACOES] + custom

    def _achar_acao(self, ident: str) -> dict | None:
        ident = str(ident or "").strip()
        for item in _ACOES:
            if item["id"] == ident:
                return dict(item)
        with self._trava:
            for item in self._acoes_custom:
                if item["id"] == ident:
                    return dict(item)
        return None

    def executar_acao(self, ident: str, confirmado: bool = False) -> dict:
        agora = self._agora()
        item = self._achar_acao(ident)
        if not item:
            raise ErroCelular("ação não autorizada", 403)
        if agora - self._ultima_acao < 0.7:
            raise ErroCelular("espere um instante antes de abrir outro painel", 429)
        if item.get("sensivel") and not confirmado:
            return {"ok": False, "precisa_confirmar": True, "acao": item}
        self._ultima_acao = agora
        if item["tipo"] == "interno":
            return {"ok": True, "tipo": "interno", "pagina": item["pagina"], "acao": item}
        try:
            self._abrir(item)
        except OSError as e:
            return {"ok": False, "erro": f"não consegui abrir {item['nome']}: {e}"}
        return {"ok": True, "tipo": item["tipo"], "acao": item}

    def _abrir(self, item: dict) -> None:
        ident = item["id"]
        if not hasattr(os, "startfile"):
            raise OSError("abrir aplicativos só é suportado no Windows")
        if item["tipo"] == "uri":
            os.startfile(item["caminho"])  # tipo: ignore[attr-defined]
            return
        if item.get("custom"):
            subprocess.Popen([item["caminho"], *item.get("args", [])], shell=False,
                             cwd=str(Path.home()), close_fds=True)
            return
        if ident == "app:navegador":
            webbrowser.open("https://www.google.com/")
            return
        if ident == "app:explorador":
            subprocess.Popen(["explorer.exe", str(Path.home())], shell=False)
            return
        if ident == "app:terminal":
            exe = shutil.which("wt.exe") or "cmd.exe"
            subprocess.Popen([exe], shell=False, cwd=str(Path.home()))
            return
        if ident == "app:notepad":
            subprocess.Popen(["notepad.exe"], shell=False)
            return
        if ident == "app:calculadora":
            subprocess.Popen(["calc.exe"], shell=False)
            return
        if ident == "app:configuracoes":
            os.startfile("ms-settings:")  # tipo: ignore[attr-defined]
            return
        raise OSError("aplicativo não configurado")

    # ---------- objetos PC -> celular ----------

    def transferir(self, titulo: str, texto: str = "", tipo: str = "cartao") -> dict:
        titulo = re.sub(r"\s+", " ", str(titulo or "")).strip()[:80]
        if not titulo:
            raise ErroCelular("título do objeto vazio")
        texto = str(texto or "")[:1000]
        tipo = str(tipo or "cartao").strip().lower()
        if tipo not in ("cartao", "projeto", "tarefa", "arquivo", "agente"):
            tipo = "cartao"
        objeto = {"id": "obj-" + uuid.uuid4().hex[:12], "tipo": tipo,
                  "titulo": titulo, "texto": texto, "criado": self._agora()}
        with self._trava:
            if len(self._objetos) >= 20:
                self._objetos.pop(next(iter(self._objetos)), None)
            self._objetos[objeto["id"]] = objeto
        return {"ok": True, "objeto": objeto}

    # ---------- estado para a interface ----------

    def estado(self) -> dict:
        agora = self._agora()
        with self._trava:
            sess = list(self._sessoes.values())
            mao = dict(self._mao) if self._mao else None
            objetos = list(self._objetos.values())
            codigo = self._codigo
            codigo_exp = self._codigo_exp
        if mao:
            mao["idade_ms"] = int(max(0.0, agora - mao["ts"]) * 1000)
            mao["ativa"] = bool(mao.get("ativa", True)) and mao["idade_ms"] <= 1200
        conectado = any(agora - s["ultimo"] <= 15 for s in sess)
        ativo = bool(self._servidor)
        esquema = "https" if self._https else "http"
        url = f"{esquema}://{self._ip}:{self._porta}/celular" if ativo else ""
        return {
            "ativo": ativo, "porta": self._porta, "ip": self._ip,
            "https": self._https, "url": url, "rede_local": not self._ip.startswith("127."),
            "aviso": self._aviso, "conectado": conectado,
            "dispositivos": len(sess), "codigo": codigo,
            "codigo_expira_s": max(0, int(codigo_exp - agora)) if codigo else 0,
            "codigo_valido": bool(codigo) and agora <= codigo_exp,
            "mao": mao, "objetos": objetos, "acoes": self.acoes(),
            "ultimo_ack": self._ultimo_ack,
        }

    # ---------- servidor local ----------

    def iniciar(self, host: str = "0.0.0.0", porta: int | None = None,
                https: bool | None = None) -> dict:
        with self._trava:
            if self._servidor:
                return self.estado()
            porta = int(porta if porta is not None else self.cfg.get("celular_porta", 8766))
            quer_https = bool(self.cfg.get("celular_https", True)) if https is None else bool(https)
            self._ip = ip_local()
            self._aviso = ""
            contexto = None
            if quer_https:
                try:
                    contexto = self._contexto_tls(self._ip)
                except Exception as e:
                    self._aviso = (f"HTTPS indisponível ({e}). A ponte abriu em HTTP; "
                                   "a câmera do celular exige HTTPS, mas o controle por toque funciona.")
                    quer_https = False
            servidor = None
            ultimo = None
            for p in range(porta, porta + 8):
                try:
                    servidor = _Servidor((host, p), _Handler)
                    break
                except OSError as e:
                    ultimo = e
            if not servidor:
                raise ErroCelular(f"não consegui abrir a porta da ponte: {ultimo}", 409)
            servidor.ponte = self
            servidor.pasta_web = self.pasta_web
            if contexto is not None:
                servidor.socket = contexto.wrap_socket(servidor.socket, server_side=True)
            self._servidor = servidor
            self._porta = int(servidor.server_address[1])
            self._https = bool(contexto is not None)
            self._thread = threading.Thread(target=servidor.serve_forever, daemon=True,
                                            name="lundercode-celular")
            self._thread.start()
        self.novo_codigo()
        self._log(f"ponte do celular em {self.estado()['url']}")
        return self.estado()

    def parar(self) -> dict:
        with self._trava:
            servidor, thread = self._servidor, self._thread
            self._servidor = None
            self._thread = None
            self._sessoes.clear()
            self._mao = None
            self._codigo = ""
            self._codigo_exp = 0.0
        with self._living_trava:
            self._living_mensagens.clear()
        if servidor:
            servidor.shutdown()
            servidor.server_close()
        if thread and thread.is_alive():
            thread.join(timeout=2)
        return self.estado()

    def _contexto_tls(self, ip: str) -> ssl.SSLContext:
        if not TEM_CRIPTO:
            raise RuntimeError("instale 'cryptography' para usar HTTPS local")
        self.pasta.mkdir(parents=True, exist_ok=True)
        cert = self.pasta / f"cert-{ip}.pem"
        chave = self.pasta / f"chave-{ip}.pem"
        if not cert.is_file() or not chave.is_file():
            priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
            nome = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "LunderCode local")])
            san = x509.SubjectAlternativeName([
                x509.DNSName("localhost"), x509.IPAddress(ipaddress.ip_address(ip)),
            ])
            agora = datetime.datetime.now(datetime.timezone.utc)
            certificado = (x509.CertificateBuilder()
                           .subject_name(nome).issuer_name(nome)
                           .public_key(priv.public_key())
                           .serial_number(x509.random_serial_number())
                           .not_valid_before(agora - datetime.timedelta(days=1))
                           .not_valid_after(agora + datetime.timedelta(days=365))
                           .add_extension(san, critical=False)
                           .sign(priv, hashes.SHA256()))
            chave.write_bytes(priv.private_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PrivateFormat.TraditionalOpenSSL,
                encryption_algorithm=serialization.NoEncryption()))
            cert.write_bytes(certificado.public_bytes(serialization.Encoding.PEM))
            try:
                os.chmod(chave, 0o600)
            except OSError:
                pass
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ctx.load_cert_chain(str(cert), str(chave))
        return ctx


class _Servidor(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False
    ponte: PonteCelular
    pasta_web: Path


class _Handler(BaseHTTPRequestHandler):
    server_version = "LunderCodeCelular/1.0"
    protocol_version = "HTTP/1.1"

    def log_message(self, *_a, **_k):
        pass

    @property
    def ponte(self) -> PonteCelular:
        return self.server.ponte

    def _cors(self, microfone: bool = False) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Permissions-Policy", "camera=(), microphone=(self)" if microfone else "camera=(self), microphone=()")
        self.send_header("Cache-Control", "no-store")

    def _json(self, dados: dict, codigo: int = 200) -> None:
        bruto = json.dumps(dados, ensure_ascii=False).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(bruto)))
        self._cors()
        self.end_headers()
        self.wfile.write(bruto)

    def _erro(self, mensagem: str, codigo: int = 400) -> None:
        self._json({"erro": mensagem}, codigo)

    def _corpo(self) -> dict:
        try:
            tamanho = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            tamanho = 0
        if tamanho <= 0 or tamanho > MAX_CORPO:
            raise ErroCelular("corpo inválido")
        bruto = self.rfile.read(tamanho)
        try:
            dados = json.loads(bruto.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise ErroCelular("JSON inválido") from None
        if not isinstance(dados, dict):
            raise ErroCelular("JSON inválido")
        return dados

    def _token(self) -> str:
        return str(self.headers.get("X-Celular-Token") or "").strip()

    def _ip(self) -> str:
        return str(self.client_address[0]) if self.client_address else ""

    def _estatico(self, nome: str, tipo: str) -> None:
        alvo = (self.server.pasta_web / nome).resolve()
        try:
            alvo.relative_to(self.server.pasta_web.resolve())
        except ValueError:
            return self._erro("não encontrado", 404)
        try:
            dados = alvo.read_bytes()
        except OSError:
            return self._erro("não encontrado", 404)
        self.send_response(200)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(dados)))
        self._cors(microfone=(nome == "living-core.html"))
        if nome.endswith(".html"):
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; "
                             "script-src 'self' https://cdn.jsdelivr.net 'wasm-unsafe-eval'; "
                             "style-src 'self'; img-src 'self' data:; media-src 'self' blob:; "
                             "connect-src 'self' https://cdn.jsdelivr.net https://storage.googleapis.com; "
                             "worker-src 'self' blob:; base-uri 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(dados)

    def do_GET(self):  # noqa: N802
        caminho = urlparse(self.path).path
        if caminho in ("/", "/celular", "/celular/"):
            return self._estatico("celular.html", "text/html; charset=utf-8")
        if caminho in ("/living-core", "/living-core/"):
            return self._estatico("living-core.html", "text/html; charset=utf-8")
        if caminho == "/living-core.js":
            return self._estatico("living-core.js", "application/javascript; charset=utf-8")
        if caminho in ("/nucleo.js", "/living-tela.js"):
            return self._estatico(caminho[1:], "application/javascript; charset=utf-8")
        if caminho == "/living-core.css":
            return self._estatico("living-core.css", "text/css; charset=utf-8")
        if caminho == "/celular.js":
            return self._estatico("celular.js", "application/javascript; charset=utf-8")
        if caminho == "/gestos.js":
            return self._estatico("gestos.js", "application/javascript; charset=utf-8")
        if caminho == "/celular.css":
            return self._estatico("celular.css", "text/css; charset=utf-8")
        if caminho in ("/api/celular/objetos", "/api/celular/estado"):
            try:
                dados = self.ponte.objetos_pendentes(self._token())
                dados["estado"] = self.ponte.estado()
                return self._json(dados)
            except ErroCelular as e:
                return self._erro(str(e), e.codigo)
        if caminho == "/api/living-core/estado":
            try:
                return self._json(self.ponte.estado_living(self._token()))
            except ErroCelular as e:
                return self._erro(str(e), e.codigo)
        return self._erro("não encontrado", 404)

    def do_POST(self):  # noqa: N802
        caminho = urlparse(self.path).path
        try:
            corpo = self._corpo()
            if caminho == "/api/celular/parear":
                return self._json(self.ponte.parear(
                    str(corpo.get("codigo", "")), str(corpo.get("dispositivo", "")), self._ip()))
            if caminho == "/api/living-core/mensagem":
                return self._json(self.ponte.enviar_living_mensagem(self._token(), str(corpo.get("texto", ""))))
            if caminho == "/api/celular/mao":
                return self._json(self.ponte.receber_mao(self._token(), corpo))
            if caminho == "/api/celular/calibrar":
                return self._json(self.ponte.calibrar(self._token(), corpo))
            if caminho == "/api/celular/confirmar":
                return self._json(self.ponte.confirmar_objeto(
                    self._token(), str(corpo.get("id", ""))))
            if caminho == "/api/celular/desconectar":
                return self._json(self.ponte.desconectar(self._token()))
        except ErroCelular as e:
            return self._erro(str(e), e.codigo)
        except (BrokenPipeError, ConnectionResetError):
            return
        return self._erro("não encontrado", 404)
