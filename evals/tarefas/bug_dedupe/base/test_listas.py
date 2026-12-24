import unittest
from listas import dedupe


class T(unittest.TestCase):
    def test_basico(self):
        self.assertEqual(sorted(dedupe([1, 1, 2])), [1, 2])
