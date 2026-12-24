def percentil(valores, p):
    if not valores:
        raise ValueError("lista vazia")
    if not 0 <= p <= 100:
        raise ValueError("p deve estar entre 0 e 100")
    v = sorted(valores)
    k = (len(v) - 1) * p / 100
    f = int(k)
    c = min(f + 1, len(v) - 1)
    return v[f] + (v[c] - v[f]) * (k - f)
