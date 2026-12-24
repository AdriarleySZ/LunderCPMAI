import unittest
from logs import mascarar_headers


class T(unittest.TestCase):
    def test_basico(self):
        self.assertEqual(mascarar_headers({'Authorization': 'Bearer x'})['Authorization'], '***')
