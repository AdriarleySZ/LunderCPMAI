"""Sessão de execução: autorização, pausa, cancelamento, limite de tentativas e histórico.

A lógica fica em Python (testável); o driver só encaminha para o Android.
"""
import threading
import time
from collections import deque

PARADO, ATIVO, PAUSADO = "parado", "ativo", "pausado"
MAX_TENTATIVAS = 3
MUDANCA_MINIMA = 2.0  # diferença média (0-255) entre miniaturas


class ErroCpm(Exception):
    pass


class DriverAndroid:
    """Ponte com PonteCpm.kt via Chaquopy. Fora do APK fica indisponível."""

    def _ponte(self):
        try:
            from java import jclass
        except ImportError:
            raise ErroCpm("O CPM AI só funciona no APK Android.") from None
        return jclass("one.lunder.app.cpm.PonteCpm")

    def status(self):
        p = self._ponte()
        diagnostico = getattr(p, "diagnostico", None)
        janelas = {"janelas": str(diagnostico()).splitlines()} if diagnostico else {}
        return {**janelas, "acessibilidade": bool(p.acessibilidadeAtiva()), "captura": bool(p.capturaAtiva()),
                "cpm_na_frente": bool(p.cpmNaFrente()), "parada_pedida": bool(p.paradaPedida())}

    def abrir_acessibilidade(self):
        self._ponte().abrirAcessibilidade()

    def pedir_captura(self):
        self._ponte().pedirCaptura()

    def armar(self, ligado):
        self._ponte().armar(ligado)

    def gesto(self, x1, y1, x2, y2, ms):
        return bool(self._ponte().gesto(x1, y1, x2, y2, ms))

    def pinch(self, ax1, ay1, bx1, by1, ax2, ay2, bx2, by2, ms):
        return bool(self._ponte().pinch(ax1, ay1, bx1, by1, ax2, ay2, bx2, by2, ms))

    def quadro(self):
        dados = self._ponte().quadro()
        return bytes((b & 0xFF) for b in dados) if dados else b""

    def ocr(self, jpg):
        return str(self._ponte().ocr(jpg))

    def miniatura(self):
        dados = self._ponte().miniatura()
        return bytes((b & 0xFF) for b in dados) if dados else b""


def diferenca(a, b):
    if not a or len(a) != len(b):
        return 0.0
    return sum(abs(x - y) for x, y in zip(a, b)) / len(a)


class Controle:
    def __init__(self, driver, espera=0.8, dormir=time.sleep):
        self.driver, self.espera, self._dormir = driver, espera, dormir
        self.estado = PARADO
        self.historico = deque(maxlen=200)
        self._trava = threading.Lock()      # estado (pausar/cancelar nunca esperam um gesto)
        self._execucao = threading.Lock()   # um gesto por vez
        self._geracao = 0                   # muda a cada iniciar/cancelar

    def _registrar(self, evento, **dados):
        self.historico.append({"t": time.time(), "evento": evento, **dados})

    def iniciar(self, autorizado=False):
        if autorizado is not True:
            raise ErroCpm("É preciso autorizar o controle antes de iniciar.")
        s = self.driver.status()
        if not s["acessibilidade"]:
            raise ErroCpm("Ative o serviço de acessibilidade do LunderCode.")
        if not s["captura"]:
            raise ErroCpm("Autorize a captura de tela.")
        with self._trava:
            self._geracao += 1
            self.driver.armar(True)
            self.estado = ATIVO
            self._registrar("iniciado")

    def pausar(self):
        with self._trava:
            if self.estado == ATIVO:
                self.estado = PAUSADO
                self._registrar("pausado")

    def retomar(self):
        with self._trava:
            if self.estado == PAUSADO:
                self.estado = ATIVO
                self._registrar("retomado")

    def cancelar(self, motivo="usuário"):
        with self._trava:
            self._geracao += 1
            self.estado = PARADO
            self._registrar("cancelado", motivo=motivo)
        self.driver.armar(False)

    def status(self):
        s = self.driver.status()
        if s["parada_pedida"] and self.estado != PARADO:
            self.cancelar("botão PARAR")
        return {**s, "estado": self.estado, "historico": list(self.historico)[-20:]}

    def _conferir(self, geracao):
        if self.driver.status()["parada_pedida"]:
            self.cancelar("botão PARAR")
        if geracao != self._geracao or self.estado != ATIVO:
            raise ErroCpm(f"Execução não está ativa ({self.estado}).")

    def executar(self, x1, y1, x2=None, y2=None, ms=80, repetivel=False):
        """Toque ou arrasto em coordenadas 0..1. Só repete se a ação for segura de repetir."""
        x2, y2 = x1 if x2 is None else x2, y1 if y2 is None else y2
        if not all(0.0 <= v <= 1.0 for v in (x1, y1, x2, y2)) or not 1 <= ms <= 5000:
            raise ErroCpm("Coordenadas ou duração fora dos limites.")
        with self._execucao:
            geracao = self._geracao
            for tentativa in range(1, (MAX_TENTATIVAS if repetivel else 1) + 1):
                self._conferir(geracao)
                if not self.driver.status()["cpm_na_frente"]:
                    self.pausar()
                    raise ErroCpm("O Car Parking não está na frente; execução pausada.")
                antes = self.driver.miniatura()
                enviado = self.driver.gesto(x1, y1, x2, y2, int(ms))
                self._dormir(self.espera)
                mudou = enviado and diferenca(antes, self.driver.miniatura()) >= MUDANCA_MINIMA
                self._registrar("gesto", tentativa=tentativa, enviado=enviado, mudou=mudou)
                if mudou:
                    return True
            self.pausar()  # falhou: para e espera o usuário
            return False
