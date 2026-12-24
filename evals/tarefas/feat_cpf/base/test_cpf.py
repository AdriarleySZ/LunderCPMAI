import unittest
from cpf import validar_cpf


class T(unittest.TestCase):
    def test_basico(self):
        self.assertTrue(validar_cpf('52998224725'))
