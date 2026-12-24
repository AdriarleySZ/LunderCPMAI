"""Biblioteca e adaptação de plots entre veículos.

As identidades dos modelos são conhecidas, mas as caixas geométricas não são
inventadas: vêm da análise da carroceria de destino ou de calibração do usuário.
"""
from __future__ import annotations

from copy import deepcopy

REGIOES = {
    "lateral_esquerda", "lateral_direita", "capo", "teto", "porta_malas",
    "para_choque_dianteiro", "para_choque_traseiro",
}

VEICULOS = {
    "nissan_silvia_s12": {
        "nome": "Nissan Silvia S12",
        "aliases": ["silvia s12", "nissan s12", "s12"],
        "perfil_geometrico": "requer_analise_ou_calibracao",
    },
    "nissan_gtr_r35": {
        "nome": "Nissan GT-R R35",
        "aliases": ["gtr r35", "gt-r r35", "nissan r35", "r35"],
        "perfil_geometrico": "requer_analise_ou_calibracao",
    },
}


class ErroAdaptacao(ValueError):
    """Não há geometria suficiente para adaptar com segurança."""


def identificar_veiculo(nome):
    chave = str(nome or "").strip().lower().replace("-", " ")
    for ident, perfil in VEICULOS.items():
        if chave == ident or chave == perfil["nome"].lower() or chave in perfil["aliases"]:
            return ident
    raise ErroAdaptacao("Veículo não cadastrado. Escolha um modelo da biblioteca.")


def _caixa(regiao):
    caixa = regiao.get("caixa") if isinstance(regiao, dict) else None
    if not isinstance(caixa, (list, tuple)) or len(caixa) != 4:
        return None
    try:
        x1, y1, x2, y2 = map(float, caixa)
    except (TypeError, ValueError):
        return None
    if not (0 <= x1 < x2 <= 1 and 0 <= y1 < y2 <= 1):
        return None
    return x1, y1, x2, y2


def adaptar_plot(referencia, carroceria_destino, veiculo_origem, veiculo_destino):
    """Reposiciona camadas nas caixas observadas do veículo de destino.

    A posição original é interpretada como coordenada relativa à região indicada.
    Não altera o desenho, cor ou ordem. Sem região confiável, a adaptação é recusada.
    """
    origem = identificar_veiculo(veiculo_origem)
    destino = identificar_veiculo(veiculo_destino)
    if origem == destino:
        raise ErroAdaptacao("Origem e destino são iguais; não há adaptação entre veículos.")
    if not isinstance(carroceria_destino, dict) or carroceria_destino.get("vista") == "desconhecida":
        raise ErroAdaptacao("A vista do veículo de destino não foi identificada.")
    regioes = {}
    for item in carroceria_destino.get("regioes", []):
        nome = item.get("nome")
        caixa = _caixa(item)
        if nome in REGIOES and caixa and item.get("visibilidade") == "visivel":
            regioes[nome] = caixa
    if not regioes:
        raise ErroAdaptacao("Nenhuma região visível e calibrável foi identificada no veículo de destino.")

    elementos = referencia.get("elements") if isinstance(referencia, dict) else None
    if not isinstance(elementos, list) or not elementos:
        raise ErroAdaptacao("A referência não contém camadas.")
    saida = deepcopy(referencia)
    avisos, adaptados = [], []
    for elemento in saida["elements"]:
        regiao = elemento.get("region")
        if regiao not in REGIOES:
            lado = referencia.get("vehicle_side", "unknown")
            regiao = {
                "left": "lateral_esquerda", "right": "lateral_direita",
                "hood": "capo", "roof": "teto", "rear": "porta_malas",
            }.get(lado)
        if regiao not in regioes:
            raise ErroAdaptacao(
                f"A camada {elemento.get('id', '?')} não tem região de origem compatível "
                "com uma região visível do veículo de destino. Reanalise a referência em uma vista identificável."
            )
        x1, y1, x2, y2 = regioes[regiao]
        pos, tam = elemento.get("position", {}), elemento.get("size", {})
        x, y = float(pos["x"]), float(pos["y"])
        w, h = float(tam["w"]), float(tam["h"])
        # Coordenadas relativas normalizadas dentro da região da imagem de origem.
        elemento["position"] = {"x": round(x1 + x * (x2 - x1), 6),
                                "y": round(y1 + y * (y2 - y1), 6)}
        elemento["size"] = {"w": round(min(1, w * (x2 - x1)), 6),
                            "h": round(min(1, h * (y2 - y1)), 6)}
        elemento["adapted_region"] = regiao
        adaptados.append(elemento.get("id"))
    saida["adaptation"] = {
        "source_vehicle": origem, "target_vehicle": destino,
        "method": "region_normalized_mapping",
        "adapted_elements": adaptados,
        "requires_visual_review": True,
        "warning": "Mapeamento geométrico inicial; revisar escala, perspectiva e encaixe antes de plotar.",
    }
    return saida
