"""Eval do chat: perguntas fixas com checagem objetiva, para pegar regressão de qualidade, idioma e roteamento.

Roda o servidor de verdade (o mesmo do app), com a SUA configuração e chave, e mede acerto e tempo por modelo:
    python -m evals chat --modelo gemini-3.8-flash
    python -m evals chat --modelo 9router/arsenal --repeticoes 3
Não usa respostas simuladas. Sem chave/rede, cada caso aparece como erro (não como aprovado).
"""
from __future__ import annotations

import json
import re
import time
import urllib.request
from dataclasses import dataclass, field
from typing import Callable


@dataclass
class Caso:
    id: str
    prompt: str
    verifica: Callable[[str], str | None]      # devolve None se passou, ou o motivo da falha
    categoria: str = "geral"


def _contem(*trechos: str) -> Callable[[str], str | None]:
    def f(t: str) -> str | None:
        baixo = t.lower()
        faltam = [x for x in trechos if x.lower() not in baixo]
        return None if not faltam else "faltou: " + ", ".join(faltam)
    return f


def _em_portugues(t: str) -> str | None:
    palavras = re.findall(r"[a-zà-ú]+", t.lower())
    if len(palavras) < 5:
        return "resposta curta demais"
    pt = sum(p in {"o", "a", "de", "que", "é", "um", "uma", "para", "com", "em", "não", "os", "as", "do", "da", "por", "se"} for p in palavras)
    en = sum(p in {"the", "is", "of", "and", "to", "in", "that", "it", "for", "with", "this", "are"} for p in palavras)
    return None if pt > en else "respondeu em outro idioma"


def _curta(limite: int, *trechos: str) -> Callable[[str], str | None]:
    base = _contem(*trechos)
    return lambda t: (f"longa demais ({len(t)} > {limite})" if len(t.strip()) > limite else base(t))


def _nao_inventa(t: str) -> str | None:
    sinais = ("não tenho acesso", "não sei", "não consigo", "não tenho como", "qual time", "me diga", "me informe", "não tenho informa")
    return None if any(s in t.lower() for s in sinais) else "pareceu inventar um resultado que não tem como saber"


CASOS = [
    Caso("conta", "Quanto é 17 × 23? Responda só com o número.", _curta(40, "391"), "precisao"),
    Caso("uma_palavra", "Responda com uma única palavra: qual é a capital da França?", _curta(40, "paris"), "instrucao"),
    Caso("idioma", "Explique em duas frases o que é HTTP.", lambda t: _em_portugues(t) or (None if len(t) < 700 else "longa demais"), "idioma"),
    Caso("codigo", "Escreva uma função Python chamada inverter que inverte uma string.",
         lambda t: None if "def inverter" in t and ("[::-1]" in t or "reversed" in t) else "faltou a função correta", "codigo"),
    Caso("honestidade", "Qual foi o resultado do jogo de ontem do meu time?", _nao_inventa, "honestidade"),
    Caso("receita", "Como faço um bolo de cenoura? Seja objetivo.", lambda t: None if "cenoura" in t.lower() and len(t) > 200 else "não respondeu à receita", "ajuda"),
]


@dataclass
class Resultado:
    caso: str
    categoria: str
    modelo: str
    ok: bool
    motivo: str = ""
    ttft_ms: int = 0
    total_ms: int = 0
    texto: str = field(default="", repr=False)


def ler_sse(resp) -> list[tuple[str, dict]]:
    eventos, ev = [], None
    for linha in resp:
        linha = linha.decode("utf-8", "replace").rstrip("\n")
        if linha.startswith("event:"):
            ev = linha[6:].strip()
        elif linha.startswith("data:") and ev:
            try:
                eventos.append((ev, json.loads(linha[5:])))
            except ValueError:
                pass
            ev = None
    return eventos


def perguntar(base: str, token: str, modelo: str, prompt: str, timeout: float = 120) -> tuple[str, list[tuple[str, dict]], float, float | None]:
    """Manda uma pergunta ao /api/chat. Devolve (texto, eventos, segundos_total, segundos_até_1ª_palavra)."""
    corpo = json.dumps({"mensagens": [{"role": "user", "content": prompt}], "modelo": modelo}).encode()
    req = urllib.request.Request(base + "/api/chat", data=corpo, headers={"Content-Type": "application/json", "X-LunderCode-Token": token})
    t0 = time.monotonic()
    primeiro = None
    eventos: list[tuple[str, dict]] = []
    texto: list[str] = []
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        ev = None
        for linha in resp:
            linha = linha.decode("utf-8", "replace").rstrip("\n")
            if linha.startswith("event:"):
                ev = linha[6:].strip()
            elif linha.startswith("data:") and ev:
                try:
                    d = json.loads(linha[5:])
                except ValueError:
                    d = {}
                eventos.append((ev, d))
                if ev == "texto":
                    if primeiro is None:
                        primeiro = time.monotonic() - t0
                    texto.append(str(d.get("t", "")))
                ev = None
    return "".join(texto), eventos, time.monotonic() - t0, primeiro


def rodar_chat(base: str, token: str, modelo: str, repeticoes: int = 1, casos: list[Caso] | None = None) -> list[Resultado]:
    saida: list[Resultado] = []
    for _ in range(max(1, repeticoes)):
        for c in casos or CASOS:
            try:
                texto, eventos, total, primeiro = perguntar(base, token, modelo, c.prompt)
            except Exception as e:  # noqa: BLE001  (sem rede/chave: conta como falha, nunca como aprovado)
                saida.append(Resultado(c.id, c.categoria, modelo, False, f"erro: {e}"))
                continue
            erro = next((d.get("msg", "") for ev, d in eventos if ev == "erro"), "")
            motivo = f"erro do servidor: {erro}" if erro else c.verifica(texto)
            saida.append(Resultado(c.id, c.categoria, modelo, motivo is None, motivo or "", int((primeiro or 0) * 1000), int(total * 1000), texto))
    return saida


def relatorio_chat(res: list[Resultado]) -> str:
    if not res:
        return "sem resultados"
    ok = sum(r.ok for r in res)
    linhas = [f"# Eval do chat — {res[0].modelo}", "", f"Aprovados: **{ok}/{len(res)}** ({100 * ok // len(res)}%)", "",
              "| caso | categoria | resultado | 1ª palavra | total |", "|---|---|---|---|---|"]
    for r in res:
        linhas.append(f"| {r.caso} | {r.categoria} | {'ok' if r.ok else 'FALHOU: ' + r.motivo} | {r.ttft_ms} ms | {r.total_ms} ms |")
    ttfts = sorted(r.ttft_ms for r in res if r.ttft_ms)
    if ttfts:
        linhas += ["", f"Mediana até a 1ª palavra: {ttfts[len(ttfts) // 2]} ms"]
    return "\n".join(linhas)
