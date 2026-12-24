"""Ícones e botões sem texto: recortes calibrados em capturas reais, comparados por correlação."""
import base64
import json
from pathlib import Path

from .base import selo

LADO = 24
LIMIAR = 0.85
DESLOCAMENTOS = (-0.3, -0.15, -0.07, 0, 0.07, 0.15, 0.3)  # fração do tamanho do botão
ESCALAS = (0.9, 1.0, 1.1)


def _recorte(img, caixa):
    w, h = img.size
    x1, y1, x2, y2 = caixa
    return img.resize((LADO, LADO), box=(x1 * w, y1 * h, x2 * w, y2 * h))


def _vetor(p):
    v = p.convert("L").tobytes()
    media = sum(v) / len(v)
    d = [x - media for x in v]
    return d, sum(x * x for x in d) ** 0.5


def _cor(p):
    return list(p.resize((1, 1), resample=4).getpixel((0, 0)))  # 4 = média da área


class Templates:
    def __init__(self, arquivo=None):
        self.arquivo = Path(arquivo) if arquivo else None
        try:
            self.itens = json.loads(self.arquivo.read_text()) if self.arquivo else []
        except (OSError, ValueError):
            self.itens = []

    def calibrar(self, nome, tela, img, caixa):
        nome = str(nome or "").strip()[:40]
        try:
            x1, y1, x2, y2 = caixa = [float(v) for v in caixa]
        except (TypeError, ValueError):
            raise ValueError("Marque o ícone na imagem.") from None
        if not nome or not (0 <= x1 < x2 <= 1 and 0 <= y1 < y2 <= 1):
            raise ValueError("Informe o nome e uma caixa válida.")
        if (x2 - x1) * img.width < 12 or (y2 - y1) * img.height < 12 or x2 - x1 > .4 or y2 - y1 > .4:
            raise ValueError("A caixa deve envolver só o ícone ou botão.")
        p = _recorte(img, caixa)
        if _vetor(p)[1] / LADO < 12:  # desvio padrão: área lisa casa com qualquer coisa
            raise ValueError("Recorte sem detalhes suficientes.")
        novo = {"nome": nome, "tela": tela, "caixa": caixa, "cor": _cor(p),
                "pixels": base64.b64encode(p.tobytes()).decode()}
        self.itens = [i for i in self.itens if (i["nome"], i["tela"]) != (nome, tela)][-79:] + [novo]
        if self.arquivo:
            self.arquivo.parent.mkdir(parents=True, exist_ok=True)
            self.arquivo.write_text(json.dumps(self.itens))

    def _melhor(self, img, item):
        from PIL import Image
        ref = Image.frombytes("RGB", (LADO, LADO), base64.b64decode(item["pixels"]))
        a, na = _vetor(ref)
        x1, y1, x2, y2 = item["caixa"]
        melhor = (0.0, None)
        for e in ESCALAS:
            w, h = (x2 - x1) * e, (y2 - y1) * e
            for dy in DESLOCAMENTOS:
                for dx in DESLOCAMENTOS:
                    cx, cy = (x1 + x2) / 2 + dx * w, (y1 + y2) / 2 + dy * h
                    c = [cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2]
                    if c[0] < 0 or c[1] < 0 or c[2] > 1 or c[3] > 1:
                        continue
                    p = _recorte(img, c)
                    b, nb = _vetor(p)
                    if not na or not nb:
                        continue
                    nota = sum(i * j for i, j in zip(a, b)) / (na * nb)
                    if nota > melhor[0]:
                        dif = max(abs(i - j) for i, j in zip(item["cor"], _cor(p)))
                        if dif <= 45:  # mesmo desenho em outra cor (ex.: botão apagado) não vale
                            melhor = (nota, c)
        return melhor

    def procurar(self, img):
        achados = []
        for item in self.itens:
            nota, caixa = self._melhor(img, item)
            if nota >= LIMIAR:
                achados.append(selo({"nome": item["nome"], "tela": item["tela"],
                                     "caixa": [round(v, 4) for v in caixa]}, nota))
        # dois nomes no mesmo lugar: fica o melhor; se quase empatam, nenhum é confiável
        achados.sort(key=lambda a: -a["confianca"])
        finais, vetados = [], []
        for a in achados:
            rival = next((f for f in finais + vetados if _iou(a["caixa"], f["caixa"]) > .5), None)
            if rival is None:
                finais.append(a)
            elif rival in finais and rival["nome"] != a["nome"] and rival["confianca"] - a["confianca"] < .03:
                finais.remove(rival)
                vetados.append(rival)
        return finais


def _iou(a, b):
    w = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    h = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    uniao = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - w * h
    return w * h / uniao if uniao else 0
