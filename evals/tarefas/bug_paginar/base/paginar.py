def paginar(itens, pagina, tamanho):
    ini = pagina * tamanho
    return itens[ini:ini + tamanho]


def total_paginas(itens, tamanho):
    return len(itens) // tamanho
