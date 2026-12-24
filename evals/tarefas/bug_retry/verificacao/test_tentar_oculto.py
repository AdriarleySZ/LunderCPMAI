import unittest
from tentar import com_retry


class Falha(Exception):
    pass


class O(unittest.TestCase):
    def test_sucesso_depois_de_falhas_com_backoff(self):
        n, soneca = {"i": 0}, []

        def fn():
            n["i"] += 1
            if n["i"] < 3:
                raise Falha(n["i"])
            return "ok"
        self.assertEqual(com_retry(fn, 5, 0.5, soneca.append), "ok")
        self.assertEqual(soneca, [0.5, 1.0])

    def test_esgotou_repassa_o_ultimo_erro_sem_dormir_no_fim(self):
        n, soneca = {"i": 0}, []

        def fn():
            n["i"] += 1
            raise Falha(n["i"])
        with self.assertRaises(Falha) as c:
            com_retry(fn, 3, 1, soneca.append)
        self.assertEqual(c.exception.args[0], 3)
        self.assertEqual(soneca, [1, 2])

    def test_so_repete_para_as_excecoes_pedidas(self):
        n = {"i": 0}

        def fn():
            n["i"] += 1
            raise KeyError("x")
        with self.assertRaises(KeyError):
            com_retry(fn, 5, 0, lambda s: None, so=(Falha,))
        self.assertEqual(n["i"], 1)

    def test_nao_engole_interrupcao(self):
        def fn():
            raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            com_retry(fn, 3, 0, lambda s: None)

    def test_tentativas_invalidas(self):
        with self.assertRaises(ValueError):
            com_retry(lambda: 1, 0)
