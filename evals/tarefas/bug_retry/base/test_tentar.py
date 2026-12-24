import unittest
from tentar import com_retry


class T(unittest.TestCase):
    def test_sucesso(self):
        self.assertEqual(com_retry(lambda: 5), 5)
