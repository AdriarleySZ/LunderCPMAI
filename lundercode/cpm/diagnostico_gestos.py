"""Validação visual de gestos com quadros reais antes/depois; nunca confunde dispatch com efeito."""
import time
from .visao.base import abrir, recortar
from .visao.telas import assinatura, semelhanca

LIMIAR_DIFERENCA = 2.0


def capturar_assinatura(driver, faixa):
    assinatura_teste = getattr(driver, "assinatura_quadro", None)
    if callable(assinatura_teste):
        return assinatura_teste(faixa)
    quadro = getattr(driver, "quadro", None)
    if not callable(quadro):
        return None
    dados = quadro()
    if not dados:
        return None
    imagem = abrir(dados)
    return assinatura(recortar(imagem, faixa))


def validar_mudanca_visual(driver, faixa, antes, esperar=0.8):
    if antes is None:
        return {"verificado": False, "mudou": False, "diferenca": 0.0,
                "motivo": "Captura anterior indisponível; gesto não pode ser validado visualmente."}
    time.sleep(esperar)
    depois = capturar_assinatura(driver, faixa)
    if depois is None:
        return {"verificado": False, "mudou": False, "diferenca": 0.0,
                "motivo": "Captura posterior indisponível; gesto não pode ser validado visualmente."}
    diferenca = round((1.0 - semelhanca(antes, depois)) * 64, 3)
    mudou = diferenca >= LIMIAR_DIFERENCA
    return {"verificado": True, "mudou": mudou, "diferenca": diferenca,
            "limiar": LIMIAR_DIFERENCA,
            "motivo": None if mudou else "O Android enviou o gesto, mas a imagem da área não mudou."}
