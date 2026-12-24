def agrupar_por(itens, chave):
    if callable(chave):
        f = chave
    else:
        def f(item):
            return item.get(chave) if isinstance(item, dict) else None
    saida = {}
    for item in itens:
        saida.setdefault(f(item), []).append(item)
    return saida
