import unittest
from series import media_movel


class T(unittest.TestCase):
    def test_basico(self):
        self.assertEqual(media_movel([1, 2, 3, 4], 2), [1.5, 2.5, 3.5])
