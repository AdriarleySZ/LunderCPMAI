import copy


def mesclar(a, b):
    saida = copy.deepcopy(a)
    for k, v in b.items():
        if isinstance(v, dict) and isinstance(saida.get(k), dict):
            saida[k] = mesclar(saida[k], v)
        else:
            saida[k] = copy.deepcopy(v)
    return saida
