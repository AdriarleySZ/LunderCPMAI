import unittest
from caminhos import dentro_de


class T(unittest.TestCase):
    def test_basico(self):
        self.assertTrue(dentro_de('/tmp/p', '/tmp/p/a.txt'))
