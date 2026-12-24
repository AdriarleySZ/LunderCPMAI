def media(valores):
    if not valores:
        return 0.0
    return sum(valores) / len(valores)


def mediana(valores):
    if not valores:
        raise ValueError("lista vazia")
    v = sorted(valores)
    n = len(v)
    meio = n // 2
    return v[meio] if n % 2 else (v[meio - 1] + v[meio]) / 2
