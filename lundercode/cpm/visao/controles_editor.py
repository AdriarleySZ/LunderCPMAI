"""Reconhecimento visual dos controles do editor CPM; não executa gestos."""
from __future__ import annotations
import json
import re

from .base import b64

PEDIDO_CONTROLES = (
    "Analise a captura ATUAL do editor do Car Parking Multiplayer usando como referência "
    "a interface: carro no centro; catálogo VINYLS na faixa inferior; painel de cor à direita "
    "com seletor e campo hexadecimal; controles de transformação ao redor/esquerda do carro; "
    "botões de confirmar/cancelar na parte inferior esquerda. "
    "Detecte somente controles realmente visíveis nesta captura. Não use coordenadas de memória "
    "nem invente controles ocultos. Retorne caixas normalizadas [x1,y1,x2,y2] na imagem inteira. "
    "Campos: editor_reconhecido (boolean), estado_tela (vinyls|teclado_hex|outro), "
    "carroceria, catalogo_vinyls, seletor_cor, campo_hex, confirmar_cor, "
    "controle_mover, controle_escala, controle_rotacao, aplicar, cancelar, "
    'confianca_global. Cada controle é objeto {"caixa":[...],"confianca":0.0, '
    '"rotulo":"texto curto"}; use null quando não estiver visível. '
    "carroceria/catalogo_vinyls/seletor_cor são áreas; os demais são alvos de toque. "
    "Em estado_tela=teclado_hex, identifique o campo hexadecimal e o botão OK se visíveis; "
    "não confunda a tecla Enter do teclado com o OK do diálogo. "
    "Responda somente JSON válido."
)

def _caixa(valor):
    if isinstance(valor, dict):
        valor = valor.get("caixa")
    if not isinstance(valor, (list, tuple)) or len(valor) != 4:
        raise ValueError
    v = [float(x) for x in valor]
    if max(v) > 1 and min(v) >= 0 and max(v) <= 100:
        v = [x / 100 for x in v]
    x1, y1, x2, y2 = v
    if not (0 <= x1 < x2 <= 1 and 0 <= y1 < y2 <= 1):
        raise ValueError
    if (x2-x1)*(y2-y1) < 0.00002:
        raise ValueError
    return v

def validar(texto):
    m = re.search(r"\{.*\}", texto, re.S)
    try:
        d = json.loads(m.group(0)) if m else None
    except (TypeError, ValueError):
        d = None
    if not isinstance(d, dict) or d.get("editor_reconhecido") is not True:
        raise ValueError("A captura não foi reconhecida como editor CPM.")
    if d.get("estado_tela") not in ("vinyls", "teclado_hex", "outro"):
        raise ValueError("Estado da tela não reconhecido.")
    try:
        confianca = float(d.get("confianca_global", 0))
    except (TypeError, ValueError):
        confianca = 0
    if not 0 <= confianca <= 1:
        confianca = 0
    if confianca < 0.85:
        raise ValueError("Confiança global abaixo de 0,85; nenhum controle será usado.")
    saida = {"editor_reconhecido": True, "estado_tela": d["estado_tela"],
             "confianca_global": round(confianca, 2), "controles": {}}
    nomes = ("carroceria", "catalogo_vinyls", "seletor_cor", "campo_hex",
             "confirmar_cor", "controle_mover", "controle_escala",
             "controle_rotacao", "aplicar", "cancelar")
    for nome in nomes:
        item = d.get(nome)
        if item is None:
            saida["controles"][nome] = None
            continue
        try:
            caixa = _caixa(item)
            c = float(item.get("confianca", 0))
            if not 0 <= c <= 1:
                raise ValueError
            if c < 0.85:
                raise ValueError
            saida["controles"][nome] = {
                "caixa": caixa, "confianca": round(c, 2),
                "rotulo": str(item.get("rotulo", ""))[:80]
            }
        except (AttributeError, TypeError, ValueError):
            saida["controles"][nome] = None
    essenciais = ("carroceria", "catalogo_vinyls", "seletor_cor")
    if saida["estado_tela"] == "vinyls":
        ausentes = [n for n in essenciais if not saida["controles"][n]]
        if ausentes:
            raise ValueError("Controles essenciais não localizados: " + ", ".join(ausentes))
    return saida

def analisar(gemini, img):
    resposta = "".join(gemini.conversar("", [{
        "role": "user", "content": PEDIDO_CONTROLES, "images": [b64(img)]
    }], {"temperature": 0.1}))
    return validar(resposta)
