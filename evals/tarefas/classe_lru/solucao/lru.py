from collections import OrderedDict


class LRU:
    def __init__(self, capacidade):
        if capacidade <= 0:
            raise ValueError("capacidade deve ser positiva")
        self._cap = capacidade
        self._d = OrderedDict()

    def get(self, chave, padrao=None):
        if chave not in self._d:
            return padrao
        self._d.move_to_end(chave)
        return self._d[chave]

    def put(self, chave, valor):
        self._d[chave] = valor
        self._d.move_to_end(chave)
        if len(self._d) > self._cap:
            self._d.popitem(last=False)

    def __len__(self):
        return len(self._d)
