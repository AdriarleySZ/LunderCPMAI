import unittest
from cache_ttl import CacheTTL


class T(unittest.TestCase):
    def test_basico(self):
        c = CacheTTL(10)
        c.set('a', 1)
        self.assertEqual(c.get('a'), 1)
