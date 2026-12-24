"""Ponteiro holográfico no sistema: a mão (câmera do celular) move o mouse real do Windows.

Só age com `holo_sistema` ligado (opt-in explícito nos Ajustes).
O mouse segue a mão de forma contínua; a pinça segura o botão esquerdo (clicar e arrastar).
Mover o mouse para o canto superior esquerdo continua sendo a saída de emergência do pyautogui.
"""

import threading
import time


class PonteiroSistema:
    MARGEM = 0.12          # reserva: usada só se a calibração por pessoa ainda não tiver rodado

    def __init__(self, cfg):
        self.cfg = cfg
        self._trava = threading.Lock()
        self._gui = None
        self._tam = None
        self._tam_em = 0.0
        self._segurando = False
        self._perdido = 0.0
        self.erro = ""

    def ativo(self) -> bool:
        return bool(self.cfg.get("holo_sistema", False))

    def _limites(self) -> tuple[float, float, float, float]:
        """(x0, x1, y0, y1): a área da câmera calibrada para a mão da pessoa (ver celular > Calibrar).

        Sem calibração, cai na margem fixa de antes — comportamento igual a quem nunca calibrou.
        """
        m = self.MARGEM
        try:
            x0 = float(self.cfg.get("holo_calib_x0", m))
            x1 = float(self.cfg.get("holo_calib_x1", 1 - m))
            y0 = float(self.cfg.get("holo_calib_y0", m))
            y1 = float(self.cfg.get("holo_calib_y1", 1 - m))
        except (TypeError, ValueError):
            return m, 1 - m, m, 1 - m
        if x1 - x0 < 0.05 or y1 - y0 < 0.05:
            return m, 1 - m, m, 1 - m
        return x0, x1, y0, y1

    def _g(self):
        if self._gui is None:
            import pyautogui
            pyautogui.FAILSAFE = True
            pyautogui.PAUSE = 0
            pyautogui.MINIMUM_DURATION = 0
            self._gui = pyautogui
        return self._gui

    def _tela(self):
        agora = time.time()
        if not self._tam or agora - self._tam_em > 5:
            self._tam = tuple(self._g().size())
            self._tam_em = agora
        return self._tam

    def processar(self, mao: dict | None) -> None:
        """Chamado a cada amostra da mão. Nunca levanta exceção."""
        if not self.ativo():
            self.soltar()
            return
        try:
            with self._trava:
                g = self._g()
                if not mao or mao.get("ativa") is False:
                    self._soltar_sem_trava()
                    return
                larg, alt = self._tela()
                x0, x1, y0, y1 = self._limites()
                nx = min(1.0, max(0.0, (float(mao["x"]) - x0) / (x1 - x0)))
                ny = min(1.0, max(0.0, (float(mao["y"]) - y0) / (y1 - y0)))
                x = int(2 + nx * (larg - 5))     # longe do canto (0,0): evita o failsafe sem querer
                y = int(2 + ny * (alt - 5))
                g.moveTo(x, y, duration=0)
                pinca = bool(mao.get("pinca"))
                if pinca and not self._segurando:
                    g.mouseDown(button="left")
                    self._segurando = True
                elif not pinca and self._segurando:
                    g.mouseUp(button="left")
                    self._segurando = False
                self.erro = ""
        except Exception as e:  # noqa: BLE001
            self.erro = f"{type(e).__name__}: {e}"[:200]

    def _soltar_sem_trava(self) -> None:
        if self._segurando:
            try:
                self._g().mouseUp(button="left")
            except Exception:  # noqa: BLE001
                pass
            self._segurando = False

    def soltar(self) -> None:
        with self._trava:
            self._soltar_sem_trava()
