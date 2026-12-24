"""Trace de cada tarefa (prompts, ferramentas, resultados, custo) e preparação de replay.

Um arquivo JSONL por tarefa em <pasta de dados>/traces/. Segredos são redigidos antes de gravar e cada
campo tem teto de tamanho. O replay re-executa a MESMA tarefa (objetivo, papéis, modelos, modo) numa
cópia isolada do workspace, opcionalmente trocando o modelo — assim dá para ver se o erro era do modelo.
"""
from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path

from . import seguranca

LIMITE_CAMPO = 24000
_RX_ID = re.compile(r"^[a-zA-Z0-9_-]{4,40}$")


class Traces:
    def __init__(self, pasta: Path, segredos_fn=None):
        self.pasta = Path(pasta)
        self.pasta.mkdir(parents=True, exist_ok=True)
        self._trava = threading.Lock()
        self._segredos_fn = segredos_fn or (lambda: [])

    def _arquivo(self, id_: str) -> Path:
        if not _RX_ID.match(str(id_)):
            raise ValueError("id de trace inválido")
        return self.pasta / f"{id_}.jsonl"

    def _limpar(self, v):
        if isinstance(v, str):
            return seguranca.redigir(v[:LIMITE_CAMPO], self._segredos_fn())
        if isinstance(v, dict):
            return {str(k): self._limpar(x) for k, x in list(v.items())[:60]}
        if isinstance(v, (list, tuple)):
            return [self._limpar(x) for x in list(v)[:60]]
        return v

    def registrar(self, id_: str, tipo: str, **dados) -> None:
        try:
            linha = json.dumps({"ts": round(time.time(), 3), "tipo": tipo, **self._limpar(dados)},
                               ensure_ascii=False, default=str)
            with self._trava, open(self._arquivo(id_), "a", encoding="utf-8") as f:
                f.write(linha + "\n")
        except (OSError, ValueError):
            pass          # observabilidade nunca derruba a tarefa

    def ler(self, id_: str) -> list[dict]:
        try:
            linhas = self._arquivo(id_).read_text(encoding="utf-8").splitlines()
        except (OSError, ValueError):
            return []
        saida = []
        for l in linhas:
            try:
                saida.append(json.loads(l))
            except ValueError:
                continue
        return saida

    def listar(self, limite: int = 30) -> list[dict]:
        itens = []
        for arq in sorted(self.pasta.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)[:limite]:
            ev = self.ler(arq.stem)
            ini = next((e for e in ev if e.get("tipo") == "inicio"), {})
            fim = next((e for e in reversed(ev) if e.get("tipo") == "fim"), {})
            itens.append({"id": arq.stem, "objetivo": str(ini.get("objetivo", ""))[:120], "estado": fim.get("estado", "em andamento"),
                          "modelos": ini.get("modelos", {}), "custo": fim.get("custo"), "eventos": len(ev)})
        return itens

    def parametros_de_replay(self, id_: str, modelo: str = "") -> dict:
        """Argumentos para `Orquestrador.iniciar` que refazem a tarefa; `modelo` troca o modelo de todos os papéis."""
        ini = next((e for e in self.ler(id_) if e.get("tipo") == "inicio"), None)
        if not ini:
            raise ValueError("trace não encontrado")
        papeis = [p for p in ini.get("papeis", []) if p != "correcao"]
        modelos = dict(ini.get("modelos") or {})
        if modelo:
            modelos = {p: modelo for p in papeis}
        return {"origem_id": id_, "objetivo": ini["objetivo"], "papeis": papeis or None, "modo": ini.get("modo", "auto"),
                "modelos": modelos or None, "pasta_original": ini.get("pasta", "")}

    def explicar_falha(self, id_: str) -> dict:
        """Onde a tarefa errou: primeira etapa que falhou e o que o ambiente respondeu. Base para evitar o mesmo erro."""
        ev = self.ler(id_)
        verifs = [e for e in ev if e.get("tipo") == "verificacao"]
        falhas = [e for e in verifs if not e.get("ok")]
        return {"id": id_, "tentativas_de_verificacao": len(verifs), "falhou_primeiro": falhas[0] if falhas else None,
                "terminou_ok": bool(verifs) and bool(verifs[-1].get("ok")),
                "erros": [e for e in ev if e.get("tipo") == "erro"][:5]}
