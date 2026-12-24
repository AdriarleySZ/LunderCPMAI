import math


def intervalo_wilson(k, n, z=1.96):
    if k < 0 or n < 0 or k > n:
        raise ValueError("k e n inválidos")
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    centro = (p + z * z / (2 * n)) / d
    margem = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, centro - margem), min(1.0, centro + margem))
