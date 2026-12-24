import re


def validar_cpf(texto):
    if not isinstance(texto, str) or not re.fullmatch(r"\d{3}\.\d{3}\.\d{3}-\d{2}|\d{11}", texto):
        return False
    d = [int(c) for c in texto if c.isdigit()]
    if len(set(d)) == 1:
        return False

    def digito(base, peso):
        r = (sum(x * p for x, p in zip(base, range(peso, 1, -1))) * 10) % 11
        return 0 if r == 10 else r
    return digito(d[:9], 10) == d[9] and digito(d[:10], 11) == d[10]
