def dedupe(itens):
    vistos, saida = set(), []
    for x in itens:
        try:
            if x in vistos:
                continue
            vistos.add(x)
        except TypeError:
            if x in saida:
                continue
        saida.append(x)
    return saida
