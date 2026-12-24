"""Gera assets/lundercode.ico e lundercode.png (orbe com anel, azul). Rode: python assets/gerar_icone.py  (precisa do Pillow)"""
import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter

S = 1024
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
fundo = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(fundo)
d.rounded_rectangle((40, 40, S - 40, S - 40), radius=230, fill=(2, 8, 34, 255))
img.alpha_composite(fundo)

brilho = Image.new("RGBA", (S, S), (0, 0, 0, 0))
b = ImageDraw.Draw(brilho)
c = S // 2
b.ellipse((c - 330, c - 330, c + 330, c + 330), outline=(60, 120, 255, 255), width=70)
b.ellipse((c - 400, c - 150, c + 400, c + 150), outline=(120, 170, 255, 220), width=34)
brilho = brilho.rotate(-18, resample=Image.BICUBIC).filter(ImageFilter.GaussianBlur(26))
img.alpha_composite(brilho)

n = Image.new("RGBA", (S, S), (0, 0, 0, 0))
g = ImageDraw.Draw(n)
g.ellipse((c - 330, c - 330, c + 330, c + 330), outline=(190, 218, 255, 255), width=26)
g.ellipse((c - 400, c - 150, c + 400, c + 150), outline=(235, 244, 255, 255), width=14)
n = n.rotate(-18, resample=Image.BICUBIC)
img.alpha_composite(n)
v = ImageDraw.Draw(img)
v.ellipse((c - 250, c - 250, c + 250, c + 250), fill=(1, 3, 14, 255))
v.ellipse((c - 250, c - 250, c + 250, c + 250), outline=(255, 255, 255, 255), width=10)

aqui = Path(__file__).parent
img.resize((512, 512), Image.LANCZOS).save(aqui / "lundercode.png")
img.save(aqui / "lundercode.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("ok")
