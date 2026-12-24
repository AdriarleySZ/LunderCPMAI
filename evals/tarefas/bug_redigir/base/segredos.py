def redigir(texto, segredos):
    for s in segredos:
        texto = texto.replace(s, '***')
    return texto
