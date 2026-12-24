def top_k(itens, k, chave=None, desc=True):
    return sorted(list(itens), key=chave or (lambda x: x), reverse=desc)[:max(0, k)]
