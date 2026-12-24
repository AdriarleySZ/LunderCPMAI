def contar_unicas(palavras):
    vistas = []
    for p in palavras:
        if p not in vistas:
            vistas.append(p)
    return len(vistas)
