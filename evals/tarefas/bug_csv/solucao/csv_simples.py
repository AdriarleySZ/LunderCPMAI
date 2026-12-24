def _fim(atual, entre_aspas):
    t = "".join(atual)
    return t if entre_aspas else t.strip()


def dividir_csv(linha):
    campos, atual, aspas, quoted, i = [], [], False, False, 0
    while i < len(linha):
        c = linha[i]
        if aspas:
            if c == '"':
                if i + 1 < len(linha) and linha[i + 1] == '"':
                    atual.append('"')
                    i += 1
                else:
                    aspas = False
            else:
                atual.append(c)
        elif c == '"' and not "".join(atual).strip():
            aspas, quoted, atual = True, True, []
        elif c == ",":
            campos.append(_fim(atual, quoted))
            atual, quoted = [], False
        else:
            atual.append(c)
        i += 1
    campos.append(_fim(atual, quoted))
    return campos
