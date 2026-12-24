import unittest
from dicts import mesclar


class T(unittest.TestCase):
    def test_basico(self):
        self.assertEqual(mesclar({'a': 1}, {'b': 2}), {'a': 1, 'b': 2})
