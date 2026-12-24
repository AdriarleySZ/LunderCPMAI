class TransicaoInvalida(Exception):
    pass


class Maquina:
    def __init__(self, transicoes, inicial):
        self._t = {k: set(v) for k, v in transicoes.items()}
        if inicial not in self._t:
            raise ValueError("estado inicial desconhecido")
        for k, alvos in self._t.items():
            for a in alvos:
                if a not in self._t:
                    raise ValueError(f"transição de {k} para estado desconhecido: {a}")
        self.estado = inicial
        self.historico = []

    def pode(self, novo):
        return novo in self._t[self.estado]

    def ir(self, novo):
        if not self.pode(novo):
            raise TransicaoInvalida(f"{self.estado} -> {novo}")
        self.historico.append((self.estado, novo))
        self.estado = novo

    @property
    def terminal(self):
        return not self._t[self.estado]
