"""LunderCode — ponto de entrada. Rode:  python lundercode_app.py   (abre a janela própria da LunderCode)"""

import argparse
import atexit
import os
import sys
import threading
import time
from pathlib import Path

from lundercode import __version__, bandeja, inicializacao, limpeza, vendor
from lundercode.janela import Janela
from lundercode.servidor import Aplicativo, criar_servidor, escrever_ponte


def pasta_web() -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / "web"


def _sem_console_travando() -> None:
    """Windows: clicar dentro da janela preta (modo "selecionar") congela o programa até apertar Enter. Desliga isso."""
    if os.name != "nt":
        return
    try:
        import ctypes
        k = ctypes.windll.kernel32
        h = k.GetStdHandle(-10)
        modo = ctypes.c_uint32()
        if k.GetConsoleMode(h, ctypes.byref(modo)):
            k.SetConsoleMode(h, (modo.value | 0x80) & ~0x40)   # ENABLE_EXTENDED_FLAGS sem ENABLE_QUICK_EDIT_MODE
    except Exception:
        pass


def _registrar_erros() -> None:
    """Sem janela preta (pythonw / .exe), erros iriam para o nada: grava em lundercode.log (pasta de dados do usuário)."""
    try:
        from lundercode.config import pasta_dados
        log = open(pasta_dados() / "lundercode.log", "a", encoding="utf-8", buffering=1)
        if sys.stdout is None:
            sys.stdout = log
        if sys.stderr is None:
            sys.stderr = log
        sys.excepthook = lambda t, v, tb: __import__("traceback").print_exception(t, v, tb, file=log)
    except Exception:
        pass


def principal() -> None:
    _registrar_erros()
    for fluxo in (sys.stdout, sys.stderr):
        try:
            fluxo.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    ap = argparse.ArgumentParser(description="LunderCode One")
    ap.add_argument("--porta", type=int, default=8765)
    ap.add_argument("--sem-navegador", "--sem-janela", dest="sem_janela", action="store_true", help="não abre janela (só o servidor)")
    ap.add_argument("--navegador", action="store_true", help="abre no navegador em vez da janela própria")
    ap.add_argument("--bandeja", action="store_true", help="fica na bandeja do sistema (usado ao iniciar com o computador)")
    ap.add_argument("--mobile", action="store_true",
                    help="modo Android/Termux: inicia o servidor local e abre a interface no navegador do celular")
    args = ap.parse_args()

    limpeza.limpar()   # restos da Mochi (hooks antigos do Claude Code), se existirem
    _sem_console_travando()

    existente = inicializacao.ja_rodando()   # uma LunderCode só: se já está aberta, só abre uma janela para ela
    if existente:
        print(f"A LunderCode One já está rodando em {existente}")
        if args.mobile:
            import shutil
            abrir = shutil.which("termux-open-url")
            if abrir:
                import subprocess
                subprocess.Popen([abrir, existente], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                print("Abra este endereço no navegador do celular: " + existente)
        elif not args.sem_janela:
            Janela(existente, forcar_navegador=args.navegador).executar()
        return

    web = pasta_web()
    if not (web / "index.html").is_file():
        sys.exit(f"Não achei a pasta web em {web}")
    app = Aplicativo(web)
    if args.mobile and app.cfg.get("router9_ativo", "sim") != "nao":
        threading.Thread(target=app.router9_processo.iniciar, daemon=True, name="lunder-router9-start").start()
    servidor = criar_servidor(app, args.porta)
    escrever_ponte(app, servidor.server_address[1])
    atexit.register(app.terminais.fechar_todas)
    atexit.register(app.laboratorio.fechar)
    url = f"http://127.0.0.1:{servidor.server_address[1]}/"
    baixando = vendor.em_segundo_plano(web)
    baixando.join(15)   # na primeira vez espera o terminal (xterm.js) baixar, para a página já abrir completa
    print(f"LunderCode One {__version__} rodando em {url}")
    threading.Thread(target=servidor.serve_forever, daemon=True, name="lundercode-servidor").start()

    if args.mobile:
        # Mantém o mesmo preparo de bibliotecas do desktop (terminal, Markdown e destaque de código).
        import shutil
        abrir = shutil.which("termux-open-url")
        if abrir:
            import subprocess
            subprocess.Popen([abrir, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            print("Abra este endereço no navegador do celular: " + url)
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pass
        finally:
            app.terminais.fechar_todas()
            app.laboratorio.fechar()
            app.router9_processo.fechar()
            servidor.shutdown()
            servidor.server_close()
        return

    janela = Janela(url, oculta=args.sem_janela or args.bandeja, bandeja=args.bandeja, forcar_navegador=args.navegador)
    icone = None
    if args.bandeja:
        icone = bandeja.criar(
            ao_abrir=janela.mostrar,
            inicio_ativo=inicializacao.ativo,
            alternar_inicio=lambda: inicializacao.definir(not inicializacao.ativo()),
            ao_sair=janela.sair,
        )
        if icone:
            inicializacao.esconder_janela_preta()   # só esconde se o ícone da bandeja existe (senão não haveria como sair)
        else:
            janela.oculta = args.sem_janela         # sem bandeja não dá para chamar a janela de volta: abre normalmente
            janela.bandeja = False
    try:
        if args.sem_janela:
            janela.fim.wait()
        else:
            if janela.executar() == "navegador":
                print("Feche esta janela (ou aperte Ctrl+C) para encerrar.")
                while not janela.fim.wait(1):
                    pass
    except KeyboardInterrupt:
        pass
    finally:
        if icone:
            try:
                icone.stop()
            except Exception:
                pass
        app.terminais.fechar_todas()
        app.router9_processo.fechar()
        servidor.shutdown()
        servidor.server_close()


if __name__ == "__main__":
    principal()
