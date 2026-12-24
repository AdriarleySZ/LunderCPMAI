import time


def com_retry(fn, tentativas=3, espera=0.0, dormir=time.sleep, so=(Exception,)):
    if tentativas < 1:
        raise ValueError("tentativas deve ser pelo menos 1")
    for i in range(tentativas):
        try:
            return fn()
        except so:
            if i == tentativas - 1:
                raise
            dormir(espera * (2 ** i))
