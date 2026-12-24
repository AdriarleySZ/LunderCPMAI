def media_movel(valores, janela):
    if janela < 1:
        raise ValueError("janela deve ser pelo menos 1")
    v = list(valores)
    if janela > len(v):
        return []
    soma = sum(v[:janela])
    saida = [soma / janela]
    for i in range(janela, len(v)):
        soma += v[i] - v[i - janela]
        saida.append(soma / janela)
    return saida
