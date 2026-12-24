#!/usr/bin/env python3
"""Junta e minifica os CSS da interface em web/app.bundle.css (1 requisição em vez de 13).
Depois de editar qualquer CSS de web/, rode:  python ferramentas/build_css.py
A ordem é a mesma de antes, então a cascata (quem sobrescreve quem) não muda."""
import re, pathlib
WEB = pathlib.Path(__file__).resolve().parent.parent / "web"
ORDEM = ["app", "laboratorio", "empresa", "escritorio", "brain", "mente", "holo", "tradutor",
         "interface", "redesign", "mobile", "fonts", "base-extra", "organizacao", "estudio", "tema-one", "jarvis"]
STR = re.compile(r'("(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\')')

def mini(css: str) -> str:
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    partes = STR.split(css)
    for i in range(0, len(partes), 2):   # só fora de textos entre aspas
        p = re.sub(r"\s+", " ", partes[i])
        p = re.sub(r"\s*([{};,>])\s*", r"\1", p)
        p = re.sub(r":\s+", ":", p)
        partes[i] = p.replace(";}", "}")
    return "".join(partes).strip()


# ---- Cores do tema acompanham o fundo ----------------------------------------------------------
# As cores azul-acinzentadas escritas à mão (hex/rgb) viram hsl() que parte do matiz da paleta do fundo:
#   --matiz (padrão 212) e --sat (padrão 1) são ajustados pelo fundo.js quando há imagem de fundo.
# Com os padrões o visual é o mesmo de antes; cores neutras e semânticas (verde, vermelho, laranja) ficam como estão.
import colorsys
MATIZ_BASE = 212
FAIXA = (175, 240)          # azul e ciano do tema
COR = re.compile(r"#([0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3})(?![0-9a-zA-Z_-])|rgba?\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*(?:,\s*([0-9.]+%?)\s*)?\)")
PROTEGIDO = re.compile(r"(--paleta-[a-z]+\s*:[^;}]*|url\([^)]*\))")


def _num(v: float) -> str:
    t = f"{v:.2f}".rstrip("0").rstrip(".")
    return t or "0"


def tematizar_cor(m: re.Match) -> str:
    if m.group(1):
        h = m.group(1)
        h = "".join(c * 2 for c in h) if len(h) == 3 else h
        r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
        alfa = None if len(h) == 6 else round(int(h[6:8], 16) / 255, 3)
    else:
        r, g, b = int(m.group(2)), int(m.group(3)), int(m.group(4))
        alfa = m.group(5)
        if alfa is not None:
            alfa = float(alfa[:-1]) / 100 if alfa.endswith("%") else float(alfa)
    if max(r, g, b) > 255:
        return m.group(0)
    hh, l, ss = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
    hh *= 360
    if ss < 0.06 or not (FAIXA[0] <= hh < FAIXA[1]):
        return m.group(0)
    delta = round(hh - MATIZ_BASE, 1)
    desloc = "" if delta == 0 else (f" + {_num(delta)}" if delta > 0 else f" - {_num(-delta)}")
    sufixo = "" if alfa is None or alfa >= 1 else f" / {_num(alfa)}"
    return f"hsl(calc(var(--matiz,{MATIZ_BASE}){desloc}) calc({_num(ss * 100)}% * var(--sat,1)) {_num(l * 100)}%{sufixo})"


def tematizar(css: str) -> str:
    partes = PROTEGIDO.split(css)
    for i in range(0, len(partes), 2):
        partes[i] = COR.sub(tematizar_cor, partes[i])
    return "".join(partes)


def main():
    saida, total = [], 0
    for nome in ORDEM:
        f = WEB / f"{nome}.css"
        txt = f.read_text(encoding="utf-8"); total += len(txt)
        saida.append(f"/* {nome}.css */\n" + mini(tematizar(txt)))
    bundle = "\n".join(saida) + "\n"
    (WEB / "app.bundle.css").write_text(bundle, encoding="utf-8")
    print(f"app.bundle.css: {len(bundle)/1024:.0f} KB (antes: {total/1024:.0f} KB em {len(ORDEM)} arquivos)")


if __name__ == "__main__":
    main()
