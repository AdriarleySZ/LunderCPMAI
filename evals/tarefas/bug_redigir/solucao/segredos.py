def redigir(texto, segredos):
    texto = "" if texto is None else str(texto)
    validos = sorted({str(s) for s in (segredos or []) if s and len(str(s)) >= 4}, key=len, reverse=True)
    for s in validos:
        texto = texto.replace(s, "***")
    return texto
