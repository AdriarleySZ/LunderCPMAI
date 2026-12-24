import time


def com_retry(fn, tentativas=3, espera=0.0, dormir=time.sleep, so=(Exception,)):
    for i in range(tentativas):
        try:
            return fn()
        except Exception:
            dormir(espera)
