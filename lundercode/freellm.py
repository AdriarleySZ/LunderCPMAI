"""Cliente do FreeLLMAPI (https://github.com/tashfeenahmed/freellmapi): um servidor local, compatível com a API da OpenAI,
que junta dezenas de provedores gratuitos e troca de um para outro quando algum atinge o limite.

Serve de base para o cliente do Gemini (modelos / capacidades / conversar).
"""

import json
import urllib.error
import urllib.request
import uuid


def mime_b64(b64: str) -> str:
    """Tipo da imagem pelo começo do base64 (o navegador manda só os bytes)."""
    for ini, tipo in (("/9j/", "image/jpeg"), ("iVBOR", "image/png"), ("R0lGOD", "image/gif"), ("UklGR", "image/webp")):
        if str(b64).startswith(ini):
            return tipo
    return "image/png"


class ErroFreeLLM(Exception):
    """Erro dos clientes de nuvem compatíveis com a API da OpenAI (Gemini, FreeLLMAPI)."""


class FreeLLM:
    NOME = "FreeLLMAPI"
    ERRO = ErroFreeLLM

    def __init__(self, url_fn, chave_fn):
        self._url_fn, self._chave_fn = url_fn, chave_fn

    @property
    def base(self) -> str:
        b = (self._url_fn() or "").strip().rstrip("/")
        if b and not b.endswith("/v1"):
            b += "/v1"
        return b

    def _pedir(self, caminho: str, dados: dict | None = None, timeout: float = 8.0):
        if not self.base:
            raise self.ERRO("Endereço do FreeLLMAPI não configurado (Ajustes → FreeLLMAPI).")
        cab = {"Content-Type": "application/json", "User-Agent": "LunderCode/1.4"}
        if self._chave_fn():
            cab["Authorization"] = "Bearer " + self._chave_fn()
        req = urllib.request.Request(self.base + caminho, data=json.dumps(dados).encode() if dados is not None else None, headers=cab)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            try:
                err = json.loads(e.read().decode("utf-8", "replace")).get("error", "")
                err = err.get("message", "") if isinstance(err, dict) else str(err)
            except Exception:
                err = ""
            if e.code in (401, 403):
                err = err or "chave recusada"
            raise self.ERRO(f"{self.NOME} respondeu {e.code}: {err}".strip()) from None
        except (urllib.error.URLError, OSError, TimeoutError, ValueError) as e:
            raise self.ERRO(self._falha_rede()) from e

    def _falha_rede(self) -> str:
        return f"não consegui falar com o FreeLLMAPI em {self.base} (ele está ligado?)"

    def testar(self) -> str:
        n = len(self.modelos())
        return f"FreeLLMAPI conectado ({n} modelos disponíveis; use 'auto' para ele escolher)."

    def modelos(self) -> list[dict]:
        d = self._pedir("/models")
        itens = d.get("data", []) if isinstance(d, dict) else []
        nomes = sorted({str(i.get("id")) for i in itens if isinstance(i, dict) and i.get("id")})
        return [{"nome": "auto", "nuvem": True}] + [{"nome": n, "nuvem": True} for n in nomes if n != "auto"]

    def capacidades(self, modelo: str) -> list[str]:
        return ["tools"]          # o gateway só repassa; visão depende do modelo, então fica desligada (use agente_modelo_visao)

    @staticmethod
    def _traduzir(mensagens: list[dict]) -> list[dict]:
        """Formato interno (role/content/images) -> formato OpenAI (ids de chamada, argumentos em texto, imagens em data URL)."""
        saida, pendentes = [], []
        for m in mensagens:
            papel = m.get("role")
            if papel == "assistant":
                novo = {"role": "assistant", "content": m.get("content") or ""}
                chamadas = []
                for ch in m.get("tool_calls") or []:
                    fn = ch.get("function") or {}
                    args = fn.get("arguments", {})
                    cid = ch.get("id") or "call_" + uuid.uuid4().hex[:12]
                    chamadas.append({"id": cid, "type": "function", "function": {
                        "name": fn.get("name", ""), "arguments": args if isinstance(args, str) else json.dumps(args, ensure_ascii=False)}})
                    pendentes.append((cid, fn.get("name", "")))
                if chamadas:
                    novo["tool_calls"] = chamadas
                saida.append(novo)
            elif papel == "tool":
                cid = None
                for i, (c, n) in enumerate(pendentes):
                    if n == m.get("tool_name"):
                        cid = pendentes.pop(i)[0]
                        break
                if cid is None and pendentes:
                    cid = pendentes.pop(0)[0]
                saida.append({"role": "tool", "tool_call_id": cid or "call_0", "content": str(m.get("content", ""))})
            elif m.get("images"):
                partes = [{"type": "text", "text": m.get("content") or ""}]
                partes += [{"type": "image_url", "image_url": {"url": "data:" + mime_b64(im) + ";base64," + im}} for im in m["images"]]
                saida.append({"role": papel or "user", "content": partes})
            else:
                saida.append({"role": papel or "user", "content": m.get("content") or ""})
        return saida

    def conversar_ferramentas(self, modelo: str, mensagens: list[dict], ferramentas: list[dict], opcoes: dict | None = None) -> dict:
        dados = {"model": modelo or "auto", "messages": self._traduzir(mensagens), "stream": False,
                 "temperature": (opcoes or {}).get("temperature", 0.3)}
        if ferramentas:
            dados["tools"] = ferramentas
        r = self._pedir("/chat/completions", dados, timeout=300)
        try:
            msg = r["choices"][0]["message"]
        except (KeyError, IndexError, TypeError):
            raise ErroFreeLLM("resposta inesperada do FreeLLMAPI: " + str(r)[:200])
        chamadas = []
        for ch in msg.get("tool_calls") or []:
            fn = ch.get("function") or {}
            args = fn.get("arguments", "{}")
            if isinstance(args, str):
                try:
                    args = json.loads(args or "{}")
                except ValueError:
                    args = {}
            chamadas.append({"id": ch.get("id"), "function": {"name": fn.get("name", ""), "arguments": args}})
        return {"role": "assistant", "content": msg.get("content") or "", "tool_calls": chamadas}
