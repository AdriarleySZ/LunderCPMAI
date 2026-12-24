"""Roteamento por tarefa com escalonamento: modelo barato para o simples, forte para o difícil.

Camadas (config): `modelo_barato`, `modelo_medio`, `modelo_forte` (vazias = sem override, o app usa o modelo
padrão). A política padrão é uma suposição; assim que `Metricas` tem dados suficientes (n e taxa de acerto
medidos pelo juiz de AMBIENTE), o dado manda: escolhe-se a camada mais barata que comprovadamente acerta.
Se o teste falhar, a próxima tentativa sobe uma camada. Cada chamada é registrada com custo e latência.
"""
from __future__ import annotations

import re

CATEGORIAS = ("triagem", "edicao", "feature", "bug", "arquitetura", "testes", "seguranca")
CAMADAS = ("barato", "medio", "forte")
ESPECIALIDADE_RH = {"triagem": "planejamento", "edicao": "programacao", "feature": "programacao", "bug": "programacao",
                    "arquitetura": "planejamento", "testes": "testes", "seguranca": "seguranca"}
PADRAO = {"triagem": "barato", "edicao": "barato", "feature": "medio", "testes": "medio",
          "bug": "forte", "arquitetura": "forte", "seguranca": "forte"}

_RX = [
    ("seguranca", re.compile(r"\b(seguran|vulnerab|xss|injec|cve|credencia|permiss[aã]o|criptograf)", re.I)),
    ("arquitetura", re.compile(r"\b(arquitet|refator|redesenh|migra[cç]|planej|desenho|estrutura do projeto|monolito)", re.I)),
    ("bug", re.compile(r"\b(bug|erro|falh|quebr|corrig|n[aã]o funciona|crash|exce[cç][aã]o|regress|travando)", re.I)),
    ("testes", re.compile(r"\b(teste|cobertura|unittest|pytest|jest)\b", re.I)),
    ("edicao", re.compile(r"\b(renomei|mude o texto|troque|ajuste o texto|typo|coment[aá]rio|formata|cor do|t[ií]tulo)\b", re.I)),
    ("feature", re.compile(r"\b(implement|adicione|crie|nova|novo|funcionalidade|feature|suporte a)\b", re.I)),
]


def classificar(objetivo: str, papel_id: str = "") -> str:
    """Categoria da tarefa por heurística (barata e previsível). O papel pode forçar a categoria."""
    if papel_id == "seguranca":
        return "seguranca"
    if papel_id == "testes":
        return "testes"
    if papel_id == "analista":
        return "arquitetura" if len(objetivo) > 400 else "triagem"
    for cat, rx in _RX:
        if rx.search(objetivo or ""):
            return cat
    return "triagem" if len(objetivo or "") < 120 else "feature"


class Roteador:
    def __init__(self, cfg, metricas=None):
        self.cfg = cfg
        self.metricas = metricas

    def _modelos(self) -> dict[str, str]:
        return {c: str(self.cfg.get(f"modelo_{c}", "") or "").strip() for c in CAMADAS}

    def ativo(self) -> bool:
        return any(self._modelos().values())

    def _camada_acima(self, camada: str, modelos: dict) -> str | None:
        ordem = [c for c in CAMADAS if modelos.get(c)]
        if camada not in ordem:                       # camada inexistente: pega a mais próxima disponível
            idx = CAMADAS.index(camada)
            ordem = sorted(ordem, key=lambda c: (abs(CAMADAS.index(c) - idx), -CAMADAS.index(c)))
            return ordem[0] if ordem else None
        i = ordem.index(camada)
        return ordem[min(i + 1, len(ordem) - 1)]

    def escolher(self, categoria: str, tentativa: int = 0) -> tuple[str, str]:
        """(modelo, motivo). modelo vazio = sem override."""
        modelos = self._modelos()
        if not any(modelos.values()):
            return "", "roteamento desligado (nenhuma camada configurada)"
        camada = PADRAO.get(categoria, "medio")
        motivo = f"política padrão: {categoria} → {camada}"
        if self.metricas is not None and tentativa == 0:
            candidatos = [m for m in modelos.values() if m]
            melhor = self.metricas.melhor_modelo(categoria, candidatos,
                                                 int(self.cfg.get("roteamento_minimo_amostras", 5) or 5),
                                                 float(self.cfg.get("roteamento_taxa_minima", 0.75) or 0.75))
            if melhor:
                return melhor["modelo"], (f"dados: {melhor['modelo']} acerta {melhor['taxa']:.0%} de {melhor['n']} "
                                          f"em {categoria} e é o mais barato que atinge o mínimo")
        escolhida = camada if modelos.get(camada) else self._camada_acima(camada, modelos)
        for _ in range(max(0, tentativa)):                 # cada falha sobe uma camada
            escolhida = self._camada_acima(escolhida, modelos) if escolhida else escolhida
            motivo = f"escalonado após falha (tentativa {tentativa + 1}) → {escolhida}"
        return (modelos.get(escolhida or "", ""), motivo)
