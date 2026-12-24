import unittest
from ranking import top_k


class T(unittest.TestCase):
    def test_basico(self):
        self.assertEqual(top_k([3, 1, 2], 2), [3, 2])
