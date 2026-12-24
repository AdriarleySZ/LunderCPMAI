"""Planejador seguro da Fase 4 do CPM AI.

Converte lundercode.plot/1 em uma fila normalizada e controlável.
Este módulo NÃO envia gestos: a execução no jogo permanece bloqueada até existir
calibração validada dos controles reais do editor CPM.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from threading import RLock

SCHEMA = "lundercode.plot/1"
CONFIANCA_MINIMA = 0.75


class ErroPlotagem(ValueError):
    """Plano inválido ou transição de estado não permitida."""


def _numero(valor, campo, minimo=0.0, maximo=1.0):
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise ErroPlotagem(f"Campo {campo} deve ser numérico.")
    valor = float(valor)
    if not math.isfinite(valor) or not minimo <= valor <= maximo:
        raise ErroPlotagem(f"Campo {campo} fora do intervalo permitido.")
    return valor


def validar_referencia(referencia):
    """Valida o schema atual, preservando a ordem fundo-frente devolvida pela visão."""
    if not isinstance(referencia, dict) or referencia.get("schema") != SCHEMA:
        raise ErroPlotagem(f"Referência deve usar o schema {SCHEMA}.")
    elementos = referencia.get("elements")
    if not isinstance(elementos, list) or not elementos:
        raise ErroPlotagem("A referência não contém camadas.")
    if referencia.get("descartados", 0):
        raise ErroPlotagem("A análise descartou elementos; revise a referência antes de continuar.")

    ids, plano = set(), []
    for indice, item in enumerate(elementos):
        if not isinstance(item, dict):
            raise ErroPlotagem(f"Camada {indice + 1} inválida.")
        ident = item.get("id")
        if not isinstance(ident, str) or not ident or ident in ids:
            raise ErroPlotagem("IDs das camadas ausentes ou duplicados.")
        ids.add(ident)
        tipo = item.get("type")
        if tipo not in ("text", "logo", "shape", "sticker"):
            raise ErroPlotagem(f"Tipo inválido na camada {ident}.")
        cor = item.get("color")
        if not isinstance(cor, str) or len(cor) != 7 or cor[0] != "#" or any(c not in "0123456789abcdefABCDEF" for c in cor[1:]):
            raise ErroPlotagem(f"Cor inválida na camada {ident}.")
        posicao, tamanho = item.get("position"), item.get("size")
        if not isinstance(posicao, dict) or not isinstance(tamanho, dict):
            raise ErroPlotagem(f"Posição ou tamanho ausente na camada {ident}.")
        x = _numero(posicao.get("x"), f"{ident}.x")
        y = _numero(posicao.get("y"), f"{ident}.y")
        w = _numero(tamanho.get("w"), f"{ident}.w")
        h = _numero(tamanho.get("h"), f"{ident}.h")
        if w <= 0 or h <= 0 or x - w / 2 < 0 or x + w / 2 > 1 or y - h / 2 < 0 or y + h / 2 > 1:
            raise ErroPlotagem(f"Camada {ident} ultrapassa os limites da imagem.")
        confianca = _numero(item.get("confidence"), f"{ident}.confidence")
        if confianca < CONFIANCA_MINIMA:
            raise ErroPlotagem(f"Camada {ident} tem confiança baixa ({confianca:.2f}); solicite nova análise.")
        rotacao = item.get("rotation", 0)
        if isinstance(rotacao, bool) or not isinstance(rotacao, (int, float)) or not math.isfinite(float(rotacao)):
            raise ErroPlotagem(f"Rotação inválida na camada {ident}.")
        sobrepoe = item.get("overlaps", [])
        if not isinstance(sobrepoe, list) or any(not isinstance(v, str) for v in sobrepoe):
            raise ErroPlotagem(f"Sobreposições inválidas na camada {ident}.")
        plano.append({
            "id": ident, "ordem": indice, "tipo": tipo,
            "conteudo": str(item.get("content", ""))[:200],
            "cor": cor.upper(), "posicao": {"x": x, "y": y},
            "tamanho": {"w": w, "h": h},
            "rotacao": float(rotacao) % 360, "confianca": confianca,
            "sobrepoe": list(sobrepoe), "estado": "pendente",
        })
    conhecidos = {c["id"] for c in plano}
    for camada in plano:
        camada["sobrepoe"] = [v for v in camada["sobrepoe"] if v in conhecidos and v != camada["id"]]
    return plano


@dataclass
class MotorPlotagem:
    """Gerencia plano, progresso e controles de sessão sem tocar no jogo."""
    referencia: dict
    camadas: list[dict] = field(init=False)
    estado: str = field(default="pronto", init=False)
    atual: int = field(default=0, init=False)
    historico: list[dict] = field(default_factory=list, init=False)
    _lock: object = field(default_factory=RLock, init=False, repr=False)

    def __post_init__(self):
        self.camadas = validar_referencia(self.referencia)
        self.historico.append({"evento": "plano_criado", "total": len(self.camadas)})

    def status(self):
        with self._lock:
            return {
                "estado": self.estado, "total": len(self.camadas),
                "concluidas": sum(c["estado"] == "concluida" for c in self.camadas),
                "atual": self.camadas[self.atual]["id"] if self.atual < len(self.camadas) else None,
                "camadas": [dict(c) for c in self.camadas],\n                "pintura_base": self.referencia.get("paint_color"),\n                "escopo": ["pintura", "vinyls"],
                "historico": [dict(e) for e in self.historico[-30:]],
                "execucao_habilitada": False,
                "aviso": "Plano preparado. Gestos automáticos bloqueados até calibrar e validar os controles reais do editor CPM.",
            }

    def iniciar(self):
        with self._lock:
            if self.estado not in ("pronto", "pausado"):
                raise ErroPlotagem(f"Não é possível iniciar no estado {self.estado}.")
            if self.atual >= len(self.camadas):
                self.estado = "concluido"
                return self.status()
            self.estado = "bloqueado"
            self.historico.append({"evento": "execucao_bloqueada", "motivo": "calibracao_editor_ausente"})
            return self.status()

    def pausar(self):
        with self._lock:
            if self.estado in ("executando", "bloqueado"):
                self.estado = "pausado"
                self.historico.append({"evento": "pausado"})
            return self.status()

    def cancelar(self):
        with self._lock:
            if self.estado not in ("concluido", "cancelado"):
                self.estado = "cancelado"
                self.historico.append({"evento": "cancelado"})
            return self.status()
