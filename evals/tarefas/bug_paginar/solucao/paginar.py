def _validar(tamanho):
    if tamanho <= 0:
        raise ValueError("tamanho deve ser positivo")


def paginar(itens, pagina, tamanho):
    _validar(tamanho)
    if pagina < 1:
        raise ValueError("a primeira página é 1")
    ini = (pagina - 1) * tamanho
    return list(itens[ini:ini + tamanho])


def total_paginas(itens, tamanho):
    _validar(tamanho)
    return -(-len(itens) // tamanho)
