import unittest
from duracoes import parse_duracao


class T(unittest.TestCase):
    def test_basico(self):
        self.assertEqual(parse_duracao('90s'), 90)
