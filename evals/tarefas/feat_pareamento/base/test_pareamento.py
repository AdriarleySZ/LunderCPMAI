import unittest
from pareamento import Pareamento


class T(unittest.TestCase):
    def test_basico(self):
        self.assertTrue(Pareamento('123456').verificar('123456'))
