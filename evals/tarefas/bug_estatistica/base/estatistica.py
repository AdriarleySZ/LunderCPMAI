def media(valores):
    return sum(valores) / len(valores)


def mediana(valores):
    v = sorted(valores)
    n = len(v)
    return v[n // 2]
