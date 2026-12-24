import hmac
import time


class PareamentoErro(Exception):
    pass


class Bloqueado(PareamentoErro):
    pass


class Expirado(PareamentoErro):
    pass


class Pareamento:
    def __init__(self, codigo, max_tentativas=5, ttl=120.0, relogio=time.monotonic):
        self._codigo = str(codigo).encode("utf-8")
        self.max_tentativas = max_tentativas
        self.ttl = ttl
        self._relogio = relogio
        self._criado = relogio()
        self.falhas = 0
        self.usado = False

    def verificar(self, tentativa):
        if self.usado or self._relogio() - self._criado >= self.ttl:
            raise Expirado("código expirado")
        if self.falhas >= self.max_tentativas:
            raise Bloqueado("tentativas esgotadas")
        if hmac.compare_digest(str(tentativa).encode("utf-8"), self._codigo):
            self.usado = True
            return True
        self.falhas += 1
        return False
