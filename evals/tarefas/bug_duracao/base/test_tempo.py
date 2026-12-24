import unittest
from tempo import formatar_duracao


class T(unittest.TestCase):
    def test_horas(self):
        self.assertEqual(formatar_duracao(3725), '1h 02m 05s')
