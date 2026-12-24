import unittest
from emissor import Emissor


class O(unittest.TestCase):
    def test_ordem_e_argumentos(self):
        e, v = Emissor(), []
        e.on("x", lambda *a, **k: v.append(("1", a, k)))
        e.on("x", lambda *a, **k: v.append(("2", a, k)))
        self.assertEqual(e.emit("x", 1, z=2), 2)
        self.assertEqual(v, [("1", (1,), {"z": 2}), ("2", (1,), {"z": 2})])

    def test_cancelar_pelo_retorno(self):
        e, v = Emissor(), []
        cancelar = e.on("x", v.append)
        e.emit("x", 1)
        cancelar()
        self.assertEqual(e.emit("x", 2), 0)
        self.assertEqual(v, [1])

    def test_once(self):
        e, v = Emissor(), []
        e.once("x", v.append)
        e.emit("x", 1)
        e.emit("x", 2)
        self.assertEqual(v, [1])

    def test_off(self):
        e, v = Emissor(), []
        e.on("x", v.append)
        e.on("x", v.append)
        e.off("x", v.append)
        self.assertEqual(e.emit("x", 1), 0)

    def test_erro_nao_derruba_os_outros(self):
        e, v = Emissor(), []

        def ruim(*a):
            raise RuntimeError("boom")
        e.on("x", ruim)
        e.on("x", v.append)
        self.assertEqual(e.emit("x", 7), 2)
        self.assertEqual(v, [7])
        self.assertEqual(len(e.erros), 1)
        self.assertEqual(e.erros[0][0], "x")
        self.assertIsInstance(e.erros[0][1], RuntimeError)

    def test_removido_durante_o_emit_nao_roda(self):
        e, v = Emissor(), []

        def segundo(*a):
            v.append("segundo")

        def primeiro(*a):
            v.append("primeiro")
            e.off("x", segundo)
        e.on("x", primeiro)
        e.on("x", segundo)
        e.emit("x")
        self.assertEqual(v, ["primeiro"])

    def test_adicionado_durante_o_emit_so_no_proximo(self):
        e, v = Emissor(), []

        def novo(*a):
            v.append("novo")

        def primeiro(*a):
            v.append("primeiro")
            e.on("x", novo)
        e.once("x", primeiro)
        e.emit("x")
        self.assertEqual(v, ["primeiro"])
        e.emit("x")
        self.assertEqual(v, ["primeiro", "novo"])

    def test_evento_desconhecido(self):
        self.assertEqual(Emissor().emit("nada"), 0)
