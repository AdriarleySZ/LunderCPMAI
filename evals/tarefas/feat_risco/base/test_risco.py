import unittest
from risco import classificar


class T(unittest.TestCase):
    def test_basico(self):
        self.assertEqual(classificar('ls -la'), 'seguro')
