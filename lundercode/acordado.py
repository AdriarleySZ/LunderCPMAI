"""Impede o Windows de dormir enquanto a LunderCode trabalha sozinha (a tela pode apagar; o computador não suspende)."""

import sys
import threading

_trava = threading.Lock()
_contador = 0
_evento: threading.Event | None = None


def _segurar(parar: threading.Event) -> None:
    try:
        import ctypes
        k = ctypes.windll.kernel32
        k.SetThreadExecutionState(0x80000001)       # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
        parar.wait()
        k.SetThreadExecutionState(0x80000000)       # volta ao normal
    except Exception:
        pass


def ligar() -> None:
    global _contador, _evento
    if sys.platform != "win32":
        return
    with _trava:
        _contador += 1
        if _contador == 1:
            _evento = threading.Event()
            threading.Thread(target=_segurar, args=(_evento,), daemon=True, name="acordado").start()


def desligar() -> None:
    global _contador, _evento
    if sys.platform != "win32":
        return
    with _trava:
        _contador = max(0, _contador - 1)
        if _contador == 0 and _evento:
            _evento.set()
            _evento = None
