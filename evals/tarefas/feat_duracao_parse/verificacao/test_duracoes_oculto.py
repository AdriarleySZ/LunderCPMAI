import unittest
from duracoes import parse_duracao as p


class O(unittest.TestCase):
    def test_exemplos(self):
        self.assertEqual(p("1h30m"), 5400)
        self.assertEqual(p("2d"), 172800)
        self.assertEqual(p("1d 2h 3m 4s"), 93784)
        self.assertEqual(p("1H30M"), 5400)

    def test_decimais_e_sem_unidade(self):
        self.assertEqual(p("1.5h"), 5400)
        self.assertEqual(p("45"), 45)
        self.assertEqual(p("0.5s"), 0.5)

    def test_tipos(self):
        self.assertIsInstance(p("90s"), int)
        self.assertIsInstance(p("0.5s"), float)

    def test_invalidos(self):
        for ruim in ("", "   ", "5x", "abc", "1h-3m", "h", "1h h"):
            with self.assertRaises(ValueError, msg=ruim):
                p(ruim)
