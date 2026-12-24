class Balde:
    def __init__(self, capacidade, por_segundo, agora=0.0):
        self.capacidade = capacidade
        self.por_segundo = por_segundo
        self.tokens = capacidade
        self.ultimo = agora

    def tentar(self, agora, custo=1):
        if custo <= 0:
            raise ValueError("custo deve ser positivo")
        dt = max(0.0, agora - self.ultimo)
        self.tokens = min(self.capacidade, self.tokens + dt * self.por_segundo)
        self.ultimo = max(self.ultimo, agora)
        if custo > self.capacidade:
            return False
        if self.tokens >= custo:
            self.tokens -= custo
            return True
        return False
