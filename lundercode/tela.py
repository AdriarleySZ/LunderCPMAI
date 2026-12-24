"""Ver e controlar a tela. Desligado por padrão: só funciona se o usuário marcar a permissão nos Ajustes.

Segurança:
- cada ação confere a permissão e o botão "Parar" (ParadaTela.parar) antes de mexer no mouse/teclado;
- pyautogui.FAILSAFE: jogar o mouse no canto superior esquerdo da tela interrompe tudo;
- o que a LunderCode vê é enviado só ao modelo escolhido (se for um modelo de nuvem, a imagem da tela sai do computador).
"""

import base64
import io
import threading
import time

LARGURA_MAX = 1280


class ErroTela(Exception):
    pass


class Tela:
    def __init__(self, permitido_fn=lambda: False):
        self._permitido = permitido_fn
        self.parada = threading.Event()
        self._escala = 1.0            # real / imagem enviada
        self._origem = (0, 0)
        self.ultima_jpg: bytes = b""

    # ---------- infraestrutura ----------
    def _gui(self):
        try:
            import pyautogui
        except Exception:
            raise ErroTela("Falta o pyautogui (pip install pyautogui) para a LunderCode mexer na tela.") from None
        pyautogui.FAILSAFE = True
        pyautogui.PAUSE = 0.15
        return pyautogui

    def _checar(self) -> None:
        if not self._permitido():
            raise ErroTela("O controle da tela está desligado. Ligue em Ajustes → Agente de jogos → Permitir que a LunderCode veja e controle a tela.")
        if self.parada.is_set():
            raise ErroTela("interrompido pelo usuário")

    def disponivel(self) -> dict:
        try:
            import pyautogui  # noqa: F401
            pg = True
        except Exception:
            pg = False
        try:
            from PIL import ImageGrab  # noqa: F401
            pil = True
        except Exception:
            pil = False
        return {"pyautogui": pg, "pillow": pil}

    # ---------- ver ----------
    def capturar(self, largura_max: int = LARGURA_MAX) -> dict:
        """Tira um print da tela inteira. Devolve {'jpg': bytes, 'b64': str, 'largura', 'altura'} (já reduzido)."""
        self._checar()
        try:
            from PIL import ImageGrab
            img = ImageGrab.grab(all_screens=False)
        except Exception as e:
            raise ErroTela(f"Não consegui capturar a tela ({e}).") from None
        real_l, real_a = img.size
        if real_l > largura_max:
            nova_a = round(real_a * largura_max / real_l)
            img = img.resize((largura_max, nova_a))
        self._escala = real_l / img.size[0]
        buf = io.BytesIO()
        img.convert("RGB").save(buf, "JPEG", quality=70)
        self.ultima_jpg = buf.getvalue()
        return {"jpg": self.ultima_jpg, "b64": base64.b64encode(self.ultima_jpg).decode(), "largura": img.size[0], "altura": img.size[1]}

    def _real(self, x: float, y: float) -> tuple[int, int]:
        return int(round(x * self._escala)), int(round(y * self._escala))

    # ---------- agir (coordenadas sempre no tamanho da imagem enviada) ----------
    def mover(self, x, y) -> str:
        self._checar()
        rx, ry = self._real(float(x), float(y))
        self._gui().moveTo(rx, ry, duration=0.25)
        return f"mouse em ({x}, {y})"

    def clicar(self, x, y, botao: str = "left", duplo: bool = False) -> str:
        self._checar()
        if botao not in ("left", "right", "middle"):
            botao = "left"
        rx, ry = self._real(float(x), float(y))
        g = self._gui()
        g.moveTo(rx, ry, duration=0.25)
        g.click(button=botao, clicks=2 if duplo else 1)
        return f"cliquei em ({x}, {y})"

    def digitar(self, texto: str) -> str:
        self._checar()
        texto = str(texto)[:2000]
        g = self._gui()
        # write() só digita caracteres ASCII; para acentos usa a área de transferência
        if texto.isascii():
            g.write(texto, interval=0.02)
        else:
            try:
                import tkinter
                r = tkinter.Tk()
                r.withdraw()
                r.clipboard_clear()
                r.clipboard_append(texto)
                r.update()
                g.hotkey("ctrl", "v")
                time.sleep(0.2)
                r.destroy()
            except Exception:
                g.write(texto.encode("ascii", "ignore").decode(), interval=0.02)
        return f"digitei {len(texto)} caracteres"

    def tecla(self, combinacao: str) -> str:
        self._checar()
        partes = [p.strip().lower() for p in str(combinacao).replace(" ", "").split("+") if p.strip()]
        if not partes or len(partes) > 4:
            raise ErroTela("combinação de teclas inválida")
        g = self._gui()
        if len(partes) == 1:
            g.press(partes[0])
        else:
            g.hotkey(*partes)
        return f"apertei {'+'.join(partes)}"

    def rolar(self, quantidade: int) -> str:
        self._checar()
        self._gui().scroll(int(max(-50, min(50, quantidade))) * 100)
        return f"rolei {quantidade}"

    def arrastar(self, x1, y1, x2, y2) -> str:
        self._checar()
        g = self._gui()
        a, b = self._real(float(x1), float(y1)), self._real(float(x2), float(y2))
        g.moveTo(*a, duration=0.2)
        g.dragTo(*b, duration=0.5, button="left")
        return "arrastei"
