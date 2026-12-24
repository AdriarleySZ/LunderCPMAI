import re


def tokens(texto):
    return re.findall(r'[a-z]+', texto.lower())
