"""Ícone da LunderCode na bandeja do sistema (opcional: precisa de pystray e Pillow; sem eles a LunderCode funciona igual)."""


def disponivel() -> bool:
    try:
        import pystray  # noqa: F401
        from PIL import Image  # noqa: F401
        return True
    except Exception:
        return False


def _imagem(tam: int = 64):
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (tam, tam), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((2, 2, tam - 3, tam - 3), fill=(3, 10, 34, 255), outline=(74, 125, 255, 255), width=4)
    d.ellipse((12, 12, tam - 13, tam - 13), outline=(190, 218, 255, 255), width=3)
    d.ellipse((tam // 2 - 5, tam // 2 - 5, tam // 2 + 5, tam // 2 + 5), fill=(255, 255, 255, 255))
    return img


def criar(ao_abrir, inicio_ativo, alternar_inicio, ao_sair):
    """Cria e já mostra o ícone. Devolve o objeto (para parar depois) ou None se não deu."""
    try:
        import pystray
        menu = pystray.Menu(
            pystray.MenuItem("Abrir a LunderCode", lambda *_: ao_abrir(), default=True),
            pystray.MenuItem("Iniciar com o computador", lambda *_: alternar_inicio(), checked=lambda *_: inicio_ativo()),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Sair", lambda *_: ao_sair()),
        )
        icone = pystray.Icon("LunderCode", _imagem(), "LunderCode", menu)
        icone.run_detached()
        return icone
    except Exception:
        return None
