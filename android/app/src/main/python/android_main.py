"""Ponto de entrada do LunderCode One dentro do APK (Chaquopy)."""
import os
import sys
import threading
import time
from pathlib import Path

_servidor = None
_porta = 0


def iniciar(pasta_dados_app: str, pasta_web: str, pasta_projetos: str, porta: int = 8765) -> int:
    """Sobe o servidor local em 127.0.0.1 e devolve a porta. Chamado pelo Kotlin."""
    global _servidor, _porta
    if _servidor is not None:
        return _porta

    os.environ["HOME"] = pasta_dados_app
    os.environ.setdefault("SHELL", "/system/bin/sh")
    os.environ["LUNDERCODE_ANDROID_APK"] = "1"
    Path(pasta_projetos).mkdir(parents=True, exist_ok=True)

    from lundercode.servidor import Aplicativo, criar_servidor, escrever_ponte
    from lundercode.config import Config

    # Primeira execução: aponta a pasta de trabalho para a pasta de projetos do app.
    try:
        cfg = Config()
        if not cfg.get("pasta_trabalho") or cfg.get("pasta_trabalho") == str(Path.home()):
            cfg.atualizar({"pasta_trabalho": pasta_projetos})
    except Exception:
        pass

    app = Aplicativo(Path(pasta_web))
    _servidor = criar_servidor(app, porta)
    _porta = _servidor.server_address[1]
    escrever_ponte(app, _porta)
    threading.Thread(target=_servidor.serve_forever, daemon=True, name="lundercode-servidor").start()
    return _porta


def parar() -> None:
    global _servidor
    if _servidor is not None:
        try:
            _servidor.shutdown()
            _servidor.server_close()
        except Exception:
            pass
        _servidor = None
