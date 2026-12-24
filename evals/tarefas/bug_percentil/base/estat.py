def percentil(valores, p):
    v = sorted(valores)
    return v[int(len(v) * p / 100)]
