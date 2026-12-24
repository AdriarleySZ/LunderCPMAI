import unittest
from semver import mais_nova


class T(unittest.TestCase):
    def test_basico(self):
        self.assertTrue(mais_nova('1.2.0', '1.1.0'))
