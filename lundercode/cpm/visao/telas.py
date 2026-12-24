"""Reconhece a tela do CPM por amostras calibradas (no aparelho do usuário) e palavras do OCR.

As palavras-chave são hipóteses, ainda não conferidas no jogo; por isso sozinhas nunca dão confiança alta.
"""
import json
import unicodedata
from pathlib import Path

from .base import selo

PALAVRAS = {
    "menu_principal": ("play", "settings", "jogar", "configuracoes"),
    "garagem": ("garage", "garagem"),
    "veiculo_selecionado": ("drive", "tuning", "dirigir"),
    "editor": ("vinyls", "paint", "body", "vinil", "pintura"),
    "adesivos": ("vinyls", "layers", "decal", "adesivos", "camadas"),
    "cores": ("color", "colour", "hex", "cor"),
    "tamanho": ("size", "scale", "tamanho"),
    "rotacao": ("rotate", "rotation", "rotacao", "girar"),
    "posicao": ("position", "move", "posicao", "mover"),
    "confirmacao": ("apply", "cancel", "buy", "confirm", "aplicar", "cancelar", "comprar"),
}


def normalizar(t):
    return unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower()


def _termos(linhas):
    return {p for l in linhas for p in normalizar(l["texto"]).split() if len(p) > 1}


def assinatura(img):
    return list(img.resize((48, 27)).tobytes())


def semelhanca(a, b):
    if len(a) != len(b) or not a:
        return 0.0
    dif = sum(abs(x - y) for x, y in zip(a, b)) / len(a)
    return max(0.0, 1.0 - dif / 64)


class Reconhecedor:
    def __init__(self, arquivo=None):
        self.arquivo = Path(arquivo) if arquivo else None
        try:
            self.amostras = json.loads(self.arquivo.read_text()) if self.arquivo else []
        except (OSError, ValueError):
            self.amostras = []

    def calibrar(self, rotulo, img, linhas):
        """Guarda assinatura reduzida e palavras, nunca a captura."""
        if rotulo not in PALAVRAS:
            raise ValueError("Tela desconhecida.")
        self.amostras = (self.amostras + [{"rotulo": rotulo, "assinatura": assinatura(img),
                                           "termos": sorted(_termos(linhas))}])[-60:]
        if self.arquivo:
            self.arquivo.parent.mkdir(parents=True, exist_ok=True)
            self.arquivo.write_text(json.dumps(self.amostras))

    def reconhecer(self, img, linhas, templates=None):
        termos, sig = _termos(linhas), assinatura(img)
        notas = {}
        for tela, palavras in PALAVRAS.items():
            n = len(termos & set(palavras))
            if n:   # só palavras: no máximo confiança média
                notas[tela] = min(0.8, 0.45 + 0.2 * (n - 1))
        for a in self.amostras:
            visual = semelhanca(sig, a["assinatura"])
            esperados = set(a["termos"])
            if esperados:
                nota = 0.5 * visual + 0.5 * len(termos & esperados) / len(termos | esperados)
            else:
                nota = min(visual, 0.8)
            notas[a["rotulo"]] = max(notas.get(a["rotulo"], 0), nota)
        icones = templates.procurar(img) if templates else []
        for tela in {i["tela"] for i in templates.itens} if templates else ():
            n = sum(i["tela"] == tela for i in icones)
            if n:
                notas[tela] = max(notas.get(tela, 0), 0.9 if n > 1 else 0.8)
            elif tela in notas:
                notas[tela] = min(notas[tela], 0.55)   # ícones calibrados sumiram: não confiar
        ordem = sorted(notas.items(), key=lambda x: -x[1])
        tela, nota = ordem[0] if ordem else ("desconhecida", 0.0)
        if len(ordem) > 1 and nota - ordem[1][1] < 0.1:
            nota = min(nota, 0.55)   # empate: pede ajuda
        return selo({"tela": tela, "elementos": linhas, "icones": icones, "alternativas": [t for t, _ in ordem[1:3]]}, nota)
