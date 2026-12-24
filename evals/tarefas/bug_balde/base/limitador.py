class Balde:
    def __init__(self, capacidade, por_segundo, agora=0.0):
        self.capacidade = capacidade
        self.por_segundo = por_segundo
        self.tokens = capacidade
        self.ultimo = agora

    def tentar(self, agora, custo=1):
        self.tokens += (agora - self.ultimo) * self.por_segundo
        self.ultimo = agora
        if self.tokens >= custo:
            self.tokens -= custo
            return True
        return False
