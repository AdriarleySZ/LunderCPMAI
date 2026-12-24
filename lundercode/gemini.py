"""Gemini (Google) pelo endpoint compatível com a API da OpenAI: chat com resposta aos poucos, visão, ferramentas e imagens.

Modelos GRÁTIS para conversa e visão (consultado em ai.google.dev, out/2026): gemini-3.8-flash,
gemini-3.6-flash e gemini-3.5-flash-lite. Os modelos que GERAM imagem não têm plano grátis (exigem faturamento ligado no Google AI Studio).
No plano grátis o Google pode usar o que você enviar para melhorar os produtos dele: não mande dados sensíveis.
A chave vai só no cabeçalho Authorization (nunca na URL nem nos registros).
"""

import base64
import json
import urllib.error
import urllib.request
import threading

from .freellm import ErroFreeLLM, FreeLLM, mime_b64

BASE = "https://generativelanguage.googleapis.com/v1beta/openai"
MODELOS_GRATIS = ("gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite")
MODELO_PADRAO = "gemini-3.8-flash"
MODELO_IMAGEM_PADRAO = "gemini-3.1-flash-lite-image"
AVISO_GRATIS = "No plano grátis o Google pode usar o que você envia para melhorar os produtos dele."


class ErroGemini(ErroFreeLLM):
    codigo: int | None = None      # código HTTP quando o erro veio da API (404 = modelo indisponível, 429 = limite)


class Gemini(FreeLLM):
    NOME = "Gemini"
    ERRO = ErroGemini

    def __init__(self, chave_fn, modelo_fn=None, imagem_fn=None, chaves_fn=None):
        self._chaves_fn = chaves_fn or (lambda: [chave_fn()])
        self._rotacao_lock = threading.Lock()
        self._indice_chave = 0
        self._chave_local = threading.local()
        super().__init__(lambda: BASE, lambda: getattr(self._chave_local, "valor", ""))
        self._modelo_fn = modelo_fn or (lambda: MODELO_PADRAO)
        self._imagem_fn = imagem_fn or (lambda: MODELO_IMAGEM_PADRAO)

    def _chaves(self) -> list[str]:
        bruto = self._chaves_fn()
        if isinstance(bruto, str):
            bruto = [bruto]
        saida = []
        for item in bruto or []:
            chave = str(item or "").strip()
            if chave and chave not in saida:
                saida.append(chave)
        return saida

    def _ordem_chaves(self) -> list[str]:
        chaves = self._chaves()
        if not chaves:
            return []
        with self._rotacao_lock:
            inicio = self._indice_chave % len(chaves)
            self._indice_chave = (self._indice_chave + 1) % len(chaves)
        return chaves[inicio:] + chaves[:inicio]

    @property
    def base(self) -> str:
        return BASE

    @property
    def modelo(self) -> str:
        return (self._modelo_fn() or MODELO_PADRAO).strip() or MODELO_PADRAO

    def _falha_rede(self) -> str:
        return "não consegui falar com o Gemini (sem internet, ou o endereço da Google está bloqueado)."

    def _pedir(self, caminho: str, dados: dict | None = None, timeout: float = 8.0):
        chaves = self._ordem_chaves()
        if not chaves:
            raise ErroGemini("Adicione pelo menos uma chave Gemini em Ajustes → LunderCode One.")
        ultimo = None
        for chave in chaves:
            self._chave_local.valor = chave
            try:
                return super()._pedir(caminho, dados, timeout)
            except ErroGemini as e:
                ultimo = e
        raise ultimo or ErroGemini("Nenhuma chave Gemini disponível.")

    def modelos(self) -> list[dict]:
        d = self._pedir("/models", None, 20)
        itens = d.get("data", []) if isinstance(d, dict) else []
        achados = sorted({str(i.get("id", "")).replace("models/", "") for i in itens if isinstance(i, dict)})
        achados = [n for n in achados if n.startswith("gemini")]
        gratis = [n for n in MODELOS_GRATIS if n in achados]
        return [{"nome": n, "nuvem": True} for n in gratis + [n for n in achados if n not in gratis]]

    def capacidades(self, modelo: str) -> list[str]:
        return ["tools", "vision"]

    def testar(self) -> str:
        nomes = [m["nome"] for m in self.modelos()]
        ok = self.modelo in nomes
        return (f"Gemini conectado ({len(nomes)} modelos). Modelo escolhido: {self.modelo}" + ("" if ok else " (não apareceu na lista da sua chave)")
                + ". " + AVISO_GRATIS)

    # ---- chat com resposta aos poucos ----
    def conversar(self, modelo: str, mensagens: list[dict], opcoes: dict | None = None):
        """Gera pedaços de texto; alterna as três chaves se uma atingir limite/erro antes do stream."""
        chaves = self._ordem_chaves()
        if not chaves:
            raise ErroGemini("Adicione pelo menos uma chave Gemini em Ajustes → LunderCode One.")
        dados = {"model": modelo or self.modelo, "messages": self._traduzir(mensagens), "stream": True,
                 "temperature": (opcoes or {}).get("temperature", 0.7)}
        ultimo_erro = None
        for chave in chaves:
            self._chave_local.valor = chave
            req = urllib.request.Request(BASE + "/chat/completions", data=json.dumps(dados).encode(),
                                         headers={"Content-Type": "application/json", "Authorization": "Bearer " + chave,
                                                  "User-Agent": "LunderCode-One/1.0"})
            recebeu = False
            try:
                with urllib.request.urlopen(req, timeout=120) as r:
                    for linha in r:
                        linha = linha.decode("utf-8", "replace").strip()
                        if not linha.startswith("data:"):
                            continue
                        corpo = linha[5:].strip()
                        if corpo == "[DONE]":
                            return
                        try:
                            delta = json.loads(corpo)["choices"][0].get("delta", {})
                        except (ValueError, KeyError, IndexError, TypeError):
                            continue
                        if delta.get("content"):
                            recebeu = True
                            yield delta["content"]
                return
            except urllib.error.HTTPError as e:
                ultimo_erro = ErroGemini(self._erro_http(e))
                ultimo_erro.codigo = e.code
                if recebeu:
                    raise ultimo_erro from None
                continue
            except (urllib.error.URLError, OSError, TimeoutError) as e:
                ultimo_erro = ErroGemini(self._falha_rede())
                if recebeu:
                    raise ultimo_erro from e
                continue
        raise ultimo_erro or ErroGemini("As três chaves Gemini falharam. Confira as chaves e os limites de uso.")

    @staticmethod
    def _erro_http(e: urllib.error.HTTPError) -> str:
        try:
            corpo = json.loads(e.read().decode("utf-8", "replace"))
            corpo = corpo[0] if isinstance(corpo, list) and corpo else corpo
            err = corpo.get("error", "") if isinstance(corpo, dict) else ""
            err = err.get("message", "") if isinstance(err, dict) else str(err)
        except Exception:
            err = ""
        if e.code in (400, 401, 403):
            dica = " Confira a chave em Ajustes → Gemini."
        elif e.code == 404:
            dica = " Esse modelo não está disponível para a sua chave: escolha outro no menu de modelos do chat."
        elif e.code == 429:
            dica = " Passou do limite do plano grátis; espere um pouco ou troque de modelo."
        else:
            dica = ""
        return f"Gemini respondeu {e.code}: {err[:200]}{dica}".strip()

    # ---- imagens ----
    def gerar_imagem(self, prompt: str, modelo: str | None = None) -> tuple[bytes, str]:
        """Devolve (bytes, extensão). Atenção: modelos de imagem do Gemini não têm plano grátis."""
        prompt = str(prompt or "").strip()
        if len(prompt) < 3:
            raise ErroGemini("Descreva a imagem que você quer.")
        r = self._pedir("/images/generations", {"model": modelo or self._imagem_fn() or MODELO_IMAGEM_PADRAO, "prompt": prompt[:2000],
                                                "n": 1, "response_format": "b64_json"}, 180)
        try:
            b64 = r["data"][0]["b64_json"]
            dados = base64.b64decode(b64, validate=False)
        except (KeyError, IndexError, TypeError, ValueError):
            raise ErroGemini("o Gemini não devolveu uma imagem (resposta: " + str(r)[:160] + ")") from None
        if len(dados) < 100:
            raise ErroGemini("o Gemini devolveu uma imagem vazia.")
        mime = mime_b64(b64)
        return dados, {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "image/gif": "gif"}.get(mime, "png")
