class SaldoInsuficiente(ValueError):
    pass


class Conta:
    def __init__(self, saldo=0):
        if saldo < 0:
            raise ValueError("saldo inicial negativo")
        self.saldo = saldo

    def depositar(self, valor):
        if valor <= 0:
            raise ValueError("valor deve ser positivo")
        self.saldo += valor

    def sacar(self, valor):
        if valor <= 0:
            raise ValueError("valor deve ser positivo")
        if valor >= self.saldo:
            raise SaldoInsuficiente("saldo insuficiente")
        self.saldo -= valor

    def transferir(self, destino, valor):
        self.sacar(valor)
        destino.depositar(valor)
