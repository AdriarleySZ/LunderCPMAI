import time


class CacheTTL:
    def __init__(self, ttl, relogio=time.monotonic, max_itens=None):
        if ttl <= 0:
            raise ValueError("ttl deve ser positivo")
        if max_itens is not None and max_itens < 1:
            raise ValueError("max_itens deve ser pelo menos 1")
        self.ttl, self._relogio, self.max_itens = ttl, relogio, max_itens
        self._d = {}

    def _limpar(self):
        agora = self._relogio()
        for k in [k for k, (_, exp) in self._d.items() if exp <= agora]:
            del self._d[k]

    def set(self, chave, valor, ttl=None):
        self._limpar()
        if chave in self._d:
            del self._d[chave]
        elif self.max_itens is not None and len(self._d) >= self.max_itens:
            del self._d[next(iter(self._d))]
        self._d[chave] = (valor, self._relogio() + (self.ttl if ttl is None else ttl))

    def get(self, chave, padrao=None):
        self._limpar()
        return self._d[chave][0] if chave in self._d else padrao

    def delete(self, chave):
        self._limpar()
        return self._d.pop(chave, None) is not None

    def __len__(self):
        self._limpar()
        return len(self._d)

    def __contains__(self, chave):
        self._limpar()
        return chave in self._d
