import unittest

from lundercode.cpm.controle import Controle, ErroCpm, PARADO, PAUSADO


class Falso:
    def __init__(self):
        self.s = dict(acessibilidade=True, captura=True, cpm_na_frente=True, parada_pedida=False)
        self.gestos, self.tela, self.muda = 0, bytes(10), True

    def status(self):
        return dict(self.s)

    def armar(self, ligado):
        self.armado = ligado

    def gesto(self, *a):
        self.gestos += 1
        if self.muda:
            self.tela = bytes([self.gestos * 20]) * 10
        return True

    def miniatura(self):
        return self.tela


class TesteControle(unittest.TestCase):
    def setUp(self):
        self.d = Falso()
        self.c = Controle(self.d, dormir=lambda s: None)

    def test_exige_autorizacao(self):
        with self.assertRaises(ErroCpm):
            self.c.iniciar()
        with self.assertRaises(ErroCpm):
            self.c.executar(.5, .5)
        self.assertEqual(self.d.gestos, 0)

    def test_executa(self):
        self.c.iniciar(True)
        self.assertTrue(self.c.executar(.5, .5))

    def test_limite_de_tentativas(self):
        self.c.iniciar(True)
        self.d.muda = False
        self.assertFalse(self.c.executar(.5, .5, repetivel=True))
        self.assertEqual((self.d.gestos, self.c.estado), (3, PAUSADO))

    def test_nao_repete_por_padrao(self):
        self.c.iniciar(True)
        self.d.muda = False
        self.c.executar(.5, .5)
        self.assertEqual(self.d.gestos, 1)

    def test_outro_app_pausa(self):
        self.c.iniciar(True)
        self.d.s["cpm_na_frente"] = False
        with self.assertRaises(ErroCpm):
            self.c.executar(.5, .5)
        self.assertEqual((self.d.gestos, self.c.estado), (0, PAUSADO))

    def test_botao_parar(self):
        self.c.iniciar(True)
        self.d.s["parada_pedida"] = True
        with self.assertRaises(ErroCpm):
            self.c.executar(.5, .5)
        self.assertEqual(self.c.estado, PARADO)
        self.assertFalse(self.d.armado)

    def test_coordenadas_invalidas(self):
        self.c.iniciar(True)
        with self.assertRaises(ErroCpm):
            self.c.executar(2, .5)


if __name__ == "__main__":
    unittest.main()
