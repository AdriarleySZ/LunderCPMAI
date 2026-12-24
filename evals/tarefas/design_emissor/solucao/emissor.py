class Emissor:
    def __init__(self):
        self._ouvintes = {}
        self.erros = []

    def _lista(self, evento):
        return self._ouvintes.setdefault(evento, [])

    def on(self, evento, fn, _uma_vez=False):
        entrada = {"fn": fn, "uma": _uma_vez}
        self._lista(evento).append(entrada)

        def cancelar():
            lista = self._lista(evento)
            for i, e in enumerate(lista):
                if e is entrada:
                    del lista[i]
                    break
        return cancelar

    def once(self, evento, fn):
        return self.on(evento, fn, True)

    def off(self, evento, fn):
        self._ouvintes[evento] = [e for e in self._lista(evento) if e["fn"] != fn]

    def emit(self, evento, *args, **kw):
        chamados = 0
        for e in list(self._lista(evento)):
            lista = self._lista(evento)
            if not any(x is e for x in lista):
                continue
            if e["uma"]:
                for i, x in enumerate(lista):
                    if x is e:
                        del lista[i]
                        break
            chamados += 1
            try:
                e["fn"](*args, **kw)
            except Exception as exc:
                self.erros.append((evento, exc))
        return chamados
