import html as _h


def renderizar_comentario(autor, texto):
    a = _h.escape(str(autor), quote=True)
    t = _h.escape(str(texto), quote=True).replace("\r\n", "\n").replace("\n", "<br>")
    return f"<p><b>{a}</b>: {t}</p>"
