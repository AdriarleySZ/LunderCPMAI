"""Cliente do servidor do OpenCode (https://opencode.ai/docs/server/).

Fala só HTTP com `opencode serve`: saúde, sessões, mensagens, permissões, diffs, arquivos e o fluxo
de eventos (SSE em /event). Nenhuma credencial aparece em log ou mensagem de erro; toda falha volta
como valor (`ErroOpenCode`) e não derruba a LunderCode.

Este módulo não conhece a interface nem o orquestrador: é a camada que pode ser trocada por outro
motor de programação sem mexer no resto.
"""

import base64
import http.client
import json
import os
import secrets
import shlex
import shutil
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import roteador9, seguranca
from .config import pasta_dados
from .core.compat import ErroOpenCode

TEMPO_PADRAO = 20.0


def _sem_barra(url: str) -> str:
    return (url or "").strip().rstrip("/")


def _porta_livre(preferida: int = 0) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind(("127.0.0.1", int(preferida or 0)))
            return int(s.getsockname()[1])
        except OSError:
            s.bind(("127.0.0.1", 0))
            return int(s.getsockname()[1])


def _dividir_modelo(modelo: str) -> dict | None:
    """'anthropic/claude-sonnet-4' -> {'providerID': 'anthropic', 'modelID': 'claude-sonnet-4'}."""
    m = str(modelo or "").strip()
    if "/" not in m:
        return None
    provedor, nome = m.split("/", 1)
    if not provedor or not nome:
        return None
    return {"providerID": provedor, "modelID": nome}


def texto_das_partes(dados: dict) -> str:
    """Junta as partes de texto de uma resposta do OpenCode v1, ignorando ferramentas e raciocínio."""
    partes = dados.get("parts") if isinstance(dados, dict) else None
    if not isinstance(partes, list):
        return ""
    textos = []
    for p in partes:
        if not isinstance(p, dict) or p.get("type") != "text":
            continue
        t = p.get("text")
        if isinstance(t, str) and t.strip():
            textos.append(t)
    return "\n".join(textos).strip()


def texto_da_mensagem_v2(mensagem: dict) -> str:
    """Texto de uma mensagem `assistant` da API v2 (campo `content`, não `parts`)."""
    if not isinstance(mensagem, dict) or mensagem.get("type") != "assistant":
        return ""
    conteudo = mensagem.get("content")
    if not isinstance(conteudo, list):
        return ""
    textos = []
    for parte in conteudo:
        if not isinstance(parte, dict) or parte.get("type") != "text":
            continue
        texto = parte.get("text")
        if isinstance(texto, str) and texto.strip():
            textos.append(texto)
    return "\n".join(textos).strip()


def _criado_em(mensagem: dict) -> float:
    """Quando a mensagem foi criada (ms desde a época); 0 quando o servidor não informa."""
    tempo = mensagem.get("time") if isinstance(mensagem, dict) else None
    valor = tempo.get("created") if isinstance(tempo, dict) else None
    try:
        return float(valor or 0)
    except (TypeError, ValueError):
        return 0.0


def _descrever_erro(mensagem: dict) -> str:
    """Traduz o erro estruturado do OpenCode numa frase acionável ('' quando não há erro).

    Sem isso, um provedor fora do ar (ECONNREFUSED), uma chave recusada ou um limite de uso
    chegavam ao usuário como "o agente terminou sem texto de resposta" — e o modelo era
    penalizado por uma falha que não é dele.
    """
    if not isinstance(mensagem, dict):
        return ""
    erro = mensagem.get("error")
    if not erro:
        info = mensagem.get("info")
        erro = info.get("error") if isinstance(info, dict) else None
    if not erro:
        return ""
    if isinstance(erro, dict):
        tipo = str(erro.get("type") or erro.get("name") or "").strip()
        dados = erro.get("data") if isinstance(erro.get("data"), dict) else {}
        texto = str(erro.get("message") or dados.get("message") or "").strip()
    else:
        tipo, texto = "", str(erro).strip()
    baixo = (tipo + " " + texto).lower()
    if "aborted" in baixo or "interrupt" in baixo:
        return "a execução foi interrompida antes de terminar"
    if any(p in baixo for p in ("transport", "econn", "connection", "unable to connect",
                                "recusada", "refused")):
        detalhe = texto or tipo or "conexão recusada"
        return ("o provedor do modelo não respondeu (" + detalhe + "). "
                "Se o modelo é do 9Router, confira se ele está aberto (Ajustes → Testar 9Router).")
    if any(p in baixo for p in ("auth", "401", "403", "unauthorized", "forbidden")):
        return "o provedor recusou a autenticação (chave inválida ou expirada)"
    if any(p in baixo for p in ("rate", "quota", "429", "limit", "insufficient")):
        return "o provedor atingiu o limite de uso (tente de novo em instantes)"
    if any(p in baixo for p in ("timeout", "timed out", "time out")):
        return "o provedor não respondeu a tempo"
    if "model" in baixo and any(p in baixo for p in ("not found", "unknown", "invalid", "unsupported")):
        return "o provedor não reconheceu o modelo escolhido"
    return "o modelo falhou sem responder" + (f" ({tipo}: {texto})" if (tipo or texto) else "")


class ClienteOpenCode:
    def __init__(self, cfg):
        self.cfg = cfg
        self.url_ativa = _sem_barra(cfg.get("opencode_url", "http://127.0.0.1:4096"))
        self._processo: subprocess.Popen | None = None
        self._log = []
        self._log_trava = threading.Lock()
        self._iniciado_por_nos = False
        self._v2 = False
        self._senha_gerada = ""
        self.pasta_ativa: Path | None = None

    # ---------- transporte ----------

    @property
    def segredos(self) -> list[str]:
        return [*seguranca.segredos_config(self.cfg), self._senha_gerada]

    def _base(self) -> str:
        return self.url_ativa or _sem_barra(self.cfg.get("opencode_url", ""))

    def _cabecalhos(self) -> dict:
        h = {"Content-Type": "application/json", "Accept": "application/json"}
        senha = str(self.cfg.get("opencode_senha", "") or "") or self._senha_gerada
        if senha:
            usuario = str(self.cfg.get("opencode_usuario", "") or "opencode")
            par = base64.b64encode(f"{usuario}:{senha}".encode("utf-8")).decode("ascii")
            h["Authorization"] = "Basic " + par
        return h

    def _pedir(self, metodo: str, caminho: str, corpo: dict | None = None, timeout: float = TEMPO_PADRAO,
               esperar_json: bool = True):
        url = self._base() + caminho
        dados = json.dumps(corpo).encode("utf-8") if corpo is not None else None
        pedido = urllib.request.Request(url, data=dados, headers=self._cabecalhos(), method=metodo)
        try:
            with urllib.request.urlopen(pedido, timeout=max(1.0, float(timeout))) as r:
                bruto = r.read()
                if not esperar_json:
                    return bruto
                if not bruto:
                    return {}
                try:
                    return json.loads(bruto.decode("utf-8"))
                except (UnicodeDecodeError, ValueError) as e:
                    inicio = bruto[:120].lstrip().lower()
                    if inicio.startswith(b"<!doctype") or inicio.startswith(b"<html"):
                        raise ErroOpenCode(
                            "o servidor do OpenCode respondeu com a página web, não com a API; "
                            "no OpenCode 2 preencha a senha do servidor em Ajustes → Laboratório."
                        ) from e
                    raise ErroOpenCode(f"resposta inválida do OpenCode em {caminho}") from e
        except urllib.error.HTTPError as e:
            detalhe = ""
            try:
                corpo_erro = e.read().decode("utf-8", "replace")
                try:
                    j = json.loads(corpo_erro)
                    detalhe = str(j.get("error") or j.get("message") or j)[:300]
                except ValueError:
                    detalhe = corpo_erro[:300]
            except OSError:
                detalhe = ""
            detalhe = seguranca.redigir(detalhe, self.segredos)
            if e.code in (401, 403):
                raise ErroOpenCode("OpenCode recusou a autenticação (confira a senha em Ajustes → Laboratório).") from e
            raise ErroOpenCode(f"OpenCode respondeu {e.code} em {caminho}" + (f": {detalhe}" if detalhe else "")) from e
        except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, OSError) as e:
            motivo = seguranca.redigir(getattr(e, "reason", e), self.segredos)
            raise ErroOpenCode(f"OpenCode não respondeu em {self._base()} ({motivo}). "
                               "Rode `opencode serve` ou configure o endereço nos Ajustes.") from e

    # ---------- saúde e configuração ----------

    def saude(self, timeout: float = 4.0) -> dict:
        """{'ok', 'versao', 'url', 'erro', 'api'} — nunca levanta exceção.

        O OpenCode 2 usa `/api/info` e exige a senha do servidor; o 1.x usava `/global/health`.
        Tentamos o 2 primeiro e mantemos o 1 como reserva para não quebrar quem já usa o antigo.
        """
        erro_v2 = ""
        try:
            r = self._pedir("GET", "/api/info", timeout=timeout)
            if isinstance(r, dict) and (r.get("version") or r.get("urls") is not None):
                self._v2 = True
                return {"ok": True, "versao": str(r.get("version", "")), "url": self._base(),
                        "erro": "", "api": "v2"}
        except ErroOpenCode as e:
            erro_v2 = str(e)
        try:
            r = self._pedir("GET", "/global/health", timeout=timeout)
            self._v2 = False
            return {"ok": bool(r.get("healthy", True)), "versao": str(r.get("version", "")),
                    "url": self._base(), "erro": "", "api": "v1"}
        except ErroOpenCode as e:
            # Se o v2 respondeu 401/HTML, esse erro é mais útil do que o 404 do endpoint antigo.
            detalhe = erro_v2 if ("senha" in erro_v2.lower() or "401" in erro_v2 or "403" in erro_v2) else str(e)
            self._v2 = False
            return {"ok": False, "versao": "", "url": self._base(), "erro": detalhe, "api": ""}

    def agentes(self) -> list[dict]:
        try:
            r = self._pedir("GET", "/api/agent" if self._v2 else "/agent")
            if self._v2 and isinstance(r, dict):
                r = r.get("data")
            return r if isinstance(r, list) else []
        except ErroOpenCode:
            return []

    def modelos(self) -> list[dict]:
        """Modelos que o servidor conhece. Na v2 eles ficam em `/api/model`, não dentro do provedor."""
        if not self._v2:
            return []           # v1 já devolve `models` dentro de /config/providers
        try:
            r = self._pedir("GET", "/api/model")
        except ErroOpenCode:
            return []
        dados = r.get("data") if isinstance(r, dict) else r
        return [m for m in (dados or []) if isinstance(m, dict)]

    def _anexar_modelos(self, provedores: list[dict]) -> None:
        """A API v2 lista os modelos à parte; sem isso o RH acha que nenhum provedor tem modelo."""
        modelos = self.modelos()
        if not modelos:
            return
        por_provedor: dict[str, list[dict]] = {}
        for m in modelos:
            pid = str(m.get("providerID") or m.get("provider") or "").strip()
            mid = str(m.get("modelID") or m.get("id") or "").strip()
            if not pid or not mid:
                continue
            item = {"id": mid, "name": str(m.get("name") or mid)}
            for chave in ("capabilities", "limit", "cost", "attachment", "reasoning", "tool_call"):
                if chave in m:
                    item[chave] = m[chave]
            por_provedor.setdefault(pid, []).append(item)
        for p in provedores:
            pid = str(p.get("id") or p.get("providerID") or "")
            if pid in por_provedor and not p.get("models"):
                p["models"] = por_provedor[pid]

    def provedores(self) -> dict:
        try:
            r = self._pedir("GET", "/api/provider" if self._v2 else "/config/providers")
            if self._v2:
                dados = r.get("data") if isinstance(r, dict) else None
                itens = dados if isinstance(dados, list) else []
                self._anexar_modelos(itens)
                return {"providers": itens, "connected": [str(p.get("id")) for p in itens
                                                          if isinstance(p, dict) and p.get("id")]}
            return r if isinstance(r, dict) else {}
        except ErroOpenCode:
            return {}

    def configurado(self, timeout: float = 4.0) -> dict:
        """Diagnóstico honesto: o servidor existe? há provedor conectado?"""
        s = self.saude(timeout=timeout)
        if not s["ok"]:
            return {"ok": False, "erro": s["erro"], "versao": "", "provedores": [], "agentes": [],
                    "api": s.get("api", "")}
        prov = self.provedores()
        if not (prov.get("providers") if isinstance(prov, dict) else None):
            # Um servidor recém-subido pode responder /api/info antes de ter os provedores prontos:
            # uma segunda olhada evita dizer "9router não injetado" logo depois de injetar.
            time.sleep(0.3)
            prov = self.provedores()
        conectados = list(prov.get("connected") or []) if isinstance(prov, dict) else []
        todos = prov.get("providers") if isinstance(prov, dict) else []
        ids = [str(p.get("id")) for p in (todos or []) if isinstance(p, dict) and p.get("id")]
        return {"ok": True, "erro": "", "versao": s["versao"], "url": self._base(),
                "provedores": conectados or ids, "conectados": conectados,
                "agentes": [a.get("name") for a in self.agentes() if isinstance(a, dict) and a.get("name")],
                "api": s.get("api", ""),
                "router9_injetado": roteador9.PROVEDOR in conectados or roteador9.PROVEDOR in ids
                                    or not roteador9.em_uso(self.cfg)}

    # ---------- sessões e mensagens ----------

    def criar_sessao(self, titulo: str, pai: str | None = None) -> dict:
        if self._v2:
            pasta = self.pasta_ativa or pasta_de_trabalho(self.cfg)
            corpo: dict = {"title": str(titulo)[:120],
                           "location": {"directory": str(pasta)}}
            if pai:
                corpo["parentID"] = pai
            r = self._pedir("POST", "/api/session", corpo)
            dados = r.get("data") if isinstance(r, dict) else None
            if not isinstance(dados, dict) or not dados.get("id"):
                raise ErroOpenCode("o OpenCode não devolveu o id da sessão")
            return dados
        corpo = {"title": str(titulo)[:120]}
        if pai:
            corpo["parentID"] = pai
        r = self._pedir("POST", "/session", corpo)
        if not isinstance(r, dict) or not r.get("id"):
            raise ErroOpenCode("o OpenCode não devolveu o id da sessão")
        return r

    def sessoes(self) -> list[dict]:
        r = self._pedir("GET", "/api/session" if self._v2 else "/session")
        if self._v2 and isinstance(r, dict):
            r = r.get("data")
        return r if isinstance(r, list) else []

    def mensagens(self, sessao: str, limite: int = 40, ordem: str = "asc") -> list[dict]:
        """Mensagens da sessão.

        `ordem="desc"` traz as MAIS RECENTES primeiro — é o que `enviar` precisa: `order=asc`
        devolve a primeira página (as mais antigas), e numa tarefa longa a resposta final fica
        de fora (era a causa de "o agente terminou sem texto de resposta" em tarefas com muitas
        ferramentas).
        """
        ordem = "desc" if str(ordem or "").lower().startswith("d") else "asc"
        if self._v2:
            r = self._pedir("GET", f"/api/session/{urllib.parse.quote(sessao)}/message"
                                   f"?limit={int(limite)}&order={ordem}")
            if isinstance(r, dict):
                r = r.get("data")
        else:
            r = self._pedir("GET", f"/session/{urllib.parse.quote(sessao)}/message?limit={int(limite)}")
        return r if isinstance(r, list) else []

    def _texto_recente(self, mensagens: list[dict], inicio_ms: float) -> tuple[str, str]:
        """(texto, erro) produzidos por ESTE envio, da mensagem mais nova para a mais antiga.

        Só considera mensagens criadas depois do prompt: sem isso, uma resposta antiga da mesma
        sessão poderia ser devolvida como se fosse o resultado da tarefa atual.
        """
        recentes = [m for m in mensagens if _criado_em(m) >= inicio_ms - 2000.0] or mensagens
        for msg in reversed(recentes):
            if not isinstance(msg, dict) or msg.get("type") != "assistant":
                continue
            texto = texto_da_mensagem_v2(msg)
            if texto:
                return texto, ""
            erro = _descrever_erro(msg)
            if erro:
                return "", erro
            if str(msg.get("finish") or "").lower() == "error":
                return "", "o modelo terminou com erro sem responder"
        return "", ""

    def _resumo_do_trabalho(self, sessao: str, timeout: float) -> tuple[str, str]:
        """Pede um resumo em texto quando o agente termina só com ferramentas (sem frase final).

        O agente às vezes conclui as edições e encerra sem escrever nada. Perguntar em texto é
        melhor do que marcar a tarefa como falha — e é proibido mexer em arquivos nesta chamada.
        """
        pedido = ("Não altere arquivos nem rode comandos. Responda apenas em texto, em no máximo 3 "
                  "frases, o que você concluiu nesta tarefa e o que ficou pendente.")
        try:
            marca = time.time() * 1000.0
            self._pedir("POST", f"/api/session/{urllib.parse.quote(sessao)}/prompt",
                        {"text": pedido}, timeout=30)
            self._pedir("POST", f"/api/experimental/session/{urllib.parse.quote(sessao)}/wait",
                        None, timeout=min(max(float(timeout), 30.0), 180.0))
            msgs = self.mensagens(sessao, 20, ordem="desc")
            msgs.reverse()
            return self._texto_recente(msgs, marca)
        except ErroOpenCode:
            return "", ""

    def _configurar_sessao(self, sessao: str, agente: str, modelo: str) -> None:
        """Na v2, agente/modelo são trocados por rotas próprias antes do prompt."""
        if agente:
            self._pedir("POST", f"/api/session/{urllib.parse.quote(sessao)}/agent",
                        {"agent": str(agente)}, timeout=15)
        m = _dividir_modelo(modelo)
        if m:
            # A API v2 chama os campos de id/providerID; a v1 usa providerID/modelID.
            self._pedir("POST", f"/api/session/{urllib.parse.quote(sessao)}/model",
                        {"model": {"id": m["modelID"], "providerID": m["providerID"]}}, timeout=15)

    def enviar(self, sessao: str, texto: str, agente: str = "", modelo: str = "", esperar: bool = True,
               timeout: float = 600.0, sistema: str = "") -> dict:
        """Envia um prompt e, quando `esperar`, aguarda a sessão ficar ociosa e devolve o texto real."""
        if self._v2:
            if agente or modelo:
                self._configurar_sessao(sessao, agente, modelo)
            inicio_ms = time.time() * 1000.0
            corpo = {"text": str(texto)}
            self._pedir("POST", f"/api/session/{urllib.parse.quote(sessao)}/prompt", corpo, timeout=30)
            if not esperar:
                return {"ok": True, "enviado": True}
            self._pedir("POST", f"/api/experimental/session/{urllib.parse.quote(sessao)}/wait",
                        None, timeout=timeout)
            msgs = self.mensagens(sessao, 40, ordem="desc")
            msgs.reverse()                    # cronológico: o resumo do trabalho depende disso
            resposta, erro = self._texto_recente(msgs, inicio_ms)
            if not resposta and not erro:
                # Concluiu com ferramentas e não escreveu a frase final: pede o resumo em texto.
                resposta, erro = self._resumo_do_trabalho(sessao, timeout)
            if erro:
                raise ErroOpenCode(erro)
            return {"ok": True, "resposta": resposta, "dados": msgs}

        corpo: dict = {"parts": [{"type": "text", "text": str(texto)}]}
        if agente:
            corpo["agent"] = agente
        m = _dividir_modelo(modelo)
        if m:
            corpo["model"] = m
        if sistema:
            corpo["system"] = str(sistema)
        rota = f"/session/{urllib.parse.quote(sessao)}/" + ("message" if esperar else "prompt_async")
        if not esperar:
            self._pedir("POST", rota, corpo, timeout=30, esperar_json=False)
            return {"ok": True, "enviado": True}
        r = self._pedir("POST", rota, corpo, timeout=timeout)
        resposta = texto_das_partes(r) if isinstance(r, dict) else ""
        if not resposta:
            erro = _descrever_erro(r)
            if erro:
                raise ErroOpenCode(erro)
        return {"ok": True, "resposta": resposta, "dados": r}

    def abortar(self, sessao: str) -> bool:
        try:
            if self._v2:
                self._pedir("POST", f"/api/session/{urllib.parse.quote(sessao)}/interrupt?resume=false",
                            None, timeout=15)
            else:
                self._pedir("POST", f"/session/{urllib.parse.quote(sessao)}/abort", {}, timeout=15)
            return True
        except ErroOpenCode:
            return False

    def responder_permissao(self, sessao: str, permissao: str, resposta: str) -> bool:
        """resposta: once | always | reject. A LunderCode nunca aprova sozinha: quem chama é a interface."""
        valor = {"uma": "once", "sempre": "always", "nao": "reject", "não": "reject",
                 "once": "once", "always": "always", "reject": "reject"}.get(str(resposta).lower())
        if not valor:
            raise ErroOpenCode("resposta de permissão inválida")
        if self._v2:
            rota = (f"/api/session/{urllib.parse.quote(sessao)}/permission/"
                    f"{urllib.parse.quote(permissao)}/reply")
            self._pedir("POST", rota, {"decision": valor}, timeout=15)
        else:
            rota = f"/session/{urllib.parse.quote(sessao)}/permissions/{urllib.parse.quote(permissao)}"
            self._pedir("POST", rota, {"response": valor}, timeout=15)
        return True

    def diff(self, sessao: str) -> list[dict]:
        try:
            if self._v2:
                r = self._pedir("GET", f"/api/session/{urllib.parse.quote(sessao)}/diff")
                r = r.get("data") if isinstance(r, dict) else r
            else:
                r = self._pedir("GET", f"/session/{urllib.parse.quote(sessao)}/diff")
            return r if isinstance(r, list) else []
        except ErroOpenCode:
            return []

    def arquivos_status(self) -> list[dict]:
        try:
            if self._v2:
                q = urllib.parse.urlencode({"directory": str(self.pasta_ativa or pasta_de_trabalho(self.cfg))})
                r = self._pedir("GET", f"/api/vcs/status?{q}")
                r = r.get("data") if isinstance(r, dict) else r
            else:
                r = self._pedir("GET", "/file/status")
            return r if isinstance(r, list) else []
        except ErroOpenCode:
            return []

    def ler_arquivo(self, caminho: str) -> str:
        if self._v2:
            rota = "/api/fs/read/" + urllib.parse.quote(str(caminho).replace("\\", "/"), safe="/")
            r = self._pedir("GET", rota)
            if isinstance(r, dict):
                return str(r.get("content") or (r.get("data") or {}).get("content") or "")
            return ""
        q = urllib.parse.urlencode({"path": caminho})
        r = self._pedir("GET", f"/file/content?{q}")
        if isinstance(r, dict):
            return str(r.get("content") or "")
        return ""

    # ---------- eventos ----------

    @staticmethod
    def _normalizar_evento_v2(dados: dict) -> tuple[str, dict]:
        """Converte os eventos da v2 para o formato que o orquestrador já entende."""
        tipo = str(dados.get("type") or dados.get("event") or "")
        payload = dados.get("data") if isinstance(dados.get("data"), dict) else dados
        sessao = str(payload.get("sessionID") or payload.get("sessionId") or "")
        if not sessao:
            return tipo, payload
        if tipo.startswith("session.tool."):
            nome = str(payload.get("name") or payload.get("tool") or "ferramenta")
            entrada = payload.get("input") if isinstance(payload.get("input"), dict) else {}
            if tipo.endswith(("input.started", "called", "progress")):
                estado = "running"
            elif tipo.endswith(("success", "completed")):
                estado = "completed"
            elif tipo.endswith(("failed", "error")):
                estado = "error"
            else:
                estado = "running"
            parte = {"type": "tool", "tool": nome, "state": {"status": estado, "input": entrada}}
            return "message.part.updated", {"sessionID": sessao, "part": parte}
        if tipo == "session.execution.succeeded":
            return "session.idle", {"sessionID": sessao}
        if tipo in ("session.execution.failed", "session.execution.error", "session.error"):
            erro = payload.get("error") or payload.get("message") or "a execução do OpenCode falhou"
            return "session.error", {"sessionID": sessao, "error": erro}
        if tipo.startswith("permission."):
            acao = str(payload.get("action") or payload.get("type") or "permissão")
            recursos = payload.get("resources") or payload.get("resource") or []
            if isinstance(recursos, list):
                recursos = ", ".join(str(x) for x in recursos)
            titulo = str(payload.get("message") or payload.get("title") or acao)
            if recursos:
                titulo += ": " + str(recursos)[:240]
            return "permission.updated", {
                "sessionID": sessao, "id": str(payload.get("id") or payload.get("permissionID") or ""),
                "type": acao, "title": titulo,
                "metadata": payload.get("metadata") or {"recurso": recursos},
            }
        return tipo, payload

    def ouvir_eventos(self, ao_evento, parar: threading.Event, reconectar_s: float = 2.0) -> None:
        """Lê o SSE (`/event` na v1, `/api/event` na v2) até `parar` ser setado."""
        base = self._base()
        partes = urllib.parse.urlsplit(base)
        host = partes.hostname or "127.0.0.1"
        porta = partes.port or (443 if partes.scheme == "https" else 80)
        caminho = (partes.path or "") + ("/api/event" if self._v2 else "/event")
        cabecalhos = {"Accept": "text/event-stream"}
        senha = str(self.cfg.get("opencode_senha", "") or "") or self._senha_gerada
        if senha:
            usuario = str(self.cfg.get("opencode_usuario", "") or "opencode")
            cabecalhos["Authorization"] = "Basic " + base64.b64encode(f"{usuario}:{senha}".encode()).decode()
        espera = reconectar_s
        while not parar.is_set():
            conexao = None
            try:
                classe = http.client.HTTPSConnection if partes.scheme == "https" else http.client.HTTPConnection
                conexao = classe(host, porta, timeout=10)
                conexao.request("GET", caminho, headers=cabecalhos)
                resposta = conexao.getresponse()
                if resposta.status != 200:
                    raise OSError(f"HTTP {resposta.status}")
                espera = reconectar_s
                linhas_dados = []
                while not parar.is_set():
                    linha = resposta.readline()
                    if not linha:
                        break
                    texto = linha.decode("utf-8", "replace").rstrip("\r\n")
                    if texto.startswith("data:"):
                        linhas_dados.append(texto[5:].strip())
                    elif texto == "" and linhas_dados:
                        bruto = "\n".join(linhas_dados)
                        linhas_dados = []
                        try:
                            dados = json.loads(bruto)
                        except ValueError:
                            continue
                        if isinstance(dados, dict):
                            if self._v2 and "data" in dados:
                                tipo, props = self._normalizar_evento_v2(dados)
                            else:
                                tipo = str(dados.get("type") or dados.get("event") or "")
                                props = dados.get("properties") if isinstance(dados.get("properties"), dict) else dados
                            try:
                                ao_evento({"tipo": tipo, "dados": props})
                            except Exception:
                                pass
            except (OSError, http.client.HTTPException, ValueError):
                if parar.wait(espera):
                    break
                espera = min(15.0, espera * 1.5)
            finally:
                try:
                    if conexao:
                        conexao.close()
                except OSError:
                    pass

    # ---------- servidor gerenciado ----------

    def _comando_servidor(self, porta: int) -> list[str] | None:
        bruto = str(self.cfg.get("opencode_comando", "") or "").strip()
        if bruto:
            try:
                partes = shlex.split(bruto, posix=(os.name != "nt"))
            except ValueError:
                return None
            return [p.replace("{porta}", str(porta)) for p in partes]
        exe = shutil.which("opencode") or shutil.which("opencode.cmd") or shutil.which("opencode.exe")
        if not exe:
            return None
        return [exe, "serve", "--port", str(porta), "--hostname", "127.0.0.1"]

    def router9_injetado(self) -> bool:
        """O servidor atual (o que for — nosso ou externo) já enxerga o provedor 9router?"""
        prov = self.provedores()
        conectados = [str(x) for x in (prov.get("connected") or [])] if isinstance(prov, dict) else []
        todos = [str(p.get("id")) for p in (prov.get("providers") or []) if isinstance(p, dict)] \
            if isinstance(prov, dict) else []
        return roteador9.PROVEDOR in conectados or roteador9.PROVEDOR in todos

    def iniciar_servidor(self, pasta: Path, espera_s: float = 20.0) -> dict:
        """Sobe `opencode serve` em 127.0.0.1 quando ainda não há servidor. Não instala nada.

        Se já havia um servidor rodando (nosso ou externo), a LunderCode não tem como injetar o
        provedor 9router nele via variável de ambiente — isso só vale para o processo que a gente
        sobe. Nesse caso avisamos (`router9_injetado: False`) em vez de fingir que está tudo certo;
        `injetar_router9_no_global()` grava o provedor na config global com a confirmação da pessoa.
        """
        atual = self.saude(timeout=2)
        if atual["ok"]:
            return {"ok": True, "url": self._base(), "ja_rodando": True, "erro": "",
                    "router9_injetado": (not roteador9.em_uso(self.cfg)) or self.router9_injetado()}
        porta = _porta_livre(int(urllib.parse.urlsplit(self._base()).port or 4096))
        cmd = self._comando_servidor(porta)
        if not cmd:
            return {"ok": False, "erro": "não achei o `opencode` no PATH. Instale o OpenCode 2 "
                                        "(`npm i -g @opencode/cli`) ou preencha o comando em Ajustes → Laboratório.",
                    "url": ""}
        senha = str(self.cfg.get("opencode_senha", "") or "")
        if not senha:
            # O OpenCode 2 gera uma senha aleatória por servidor. Definimos uma nossa para o cliente
            # conseguir falar com ele sem gravar credencial no disco.
            senha = secrets.token_urlsafe(24)
            self._senha_gerada = senha
        env = seguranca.env_limpo({
            "OPENCODE_SERVER_USERNAME": str(self.cfg.get("opencode_usuario", "") or "opencode"),
            "OPENCODE_SERVER_PASSWORD": senha,
            **roteador9.env_opencode(self.cfg),   # 9Router e/ou OpenRouter, sem gravar chaves em disco
        })
        try:
            self._processo = subprocess.Popen(
                cmd, cwd=str(pasta), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace",
                creationflags=(subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0),
            )
        except (OSError, ValueError) as e:
            return {"ok": False, "erro": f"não consegui iniciar o OpenCode: {seguranca.redigir(e, self.segredos)}", "url": ""}
        self._iniciado_por_nos = True
        self.url_ativa = f"http://127.0.0.1:{porta}"

        def ler_saida():
            try:
                for linha in self._processo.stdout or []:
                    with self._log_trava:
                        self._log.append(linha.rstrip()[:2000])
                        self._log = self._log[-200:]
            except (OSError, ValueError):
                pass

        threading.Thread(target=ler_saida, daemon=True, name="opencode-log").start()
        limite = time.time() + max(3.0, espera_s)
        while time.time() < limite:
            s = self.saude(timeout=2)
            if s["ok"]:
                return {"ok": True, "url": self._base(), "ja_rodando": False, "erro": "",
                        "router9_injetado": True}
            if self._processo.poll() is not None:
                with self._log_trava:
                    detalhe = " ".join(self._log[-6:])
                self._senha_gerada = ""
                return {"ok": False, "url": "", "erro": "o OpenCode encerrou ao iniciar: " + seguranca.redigir(detalhe, self.segredos)}
            time.sleep(0.5)
        self.parar_servidor()
        return {"ok": False, "url": "", "erro": "o OpenCode não ficou pronto a tempo (veja os logs)."}

    def injetar_router9_no_global(self) -> dict:
        """Grava o provedor 9router na config GLOBAL do OpenCode, com a confirmação da pessoa.

        Usado quando `iniciar_servidor` encontra um `opencode serve` externo sem o 9router: não
        tocamos no arquivo sem pedir — a interface chama isto só depois do clique de confirmação.
        """
        modelos = roteador9.modelos_do_combo(self.cfg)
        return roteador9.gravar_no_global(self.cfg, modelos)

    def log_servidor(self, n: int = 80) -> list[str]:
        with self._log_trava:
            return list(self._log[-n:])

    def parar_servidor(self) -> bool:
        """Encerra apenas o servidor que esta LunderCode subiu; um servidor externo não é tocado."""
        if not self._iniciado_por_nos or not self._processo:
            return False
        seguranca.matar_arvore(self._processo)
        self._processo = None
        self._iniciado_por_nos = False
        self._senha_gerada = ""
        self._v2 = False
        return True


def pasta_de_trabalho(cfg) -> Path:
    """Workspace autorizado do Laboratório, validado e criado se necessário."""
    bruto = str(cfg.get("lab_pasta", "") or "").strip() or str(cfg.get("pasta_trabalho", "") or "").strip()
    base = Path(bruto).expanduser() if bruto else pasta_dados()
    try:
        base.mkdir(parents=True, exist_ok=True)
    except OSError:
        base = pasta_dados()
    return base.resolve()
