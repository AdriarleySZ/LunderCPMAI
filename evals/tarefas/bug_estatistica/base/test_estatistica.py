import unittest
from estatistica import media, mediana


class Basico(unittest.TestCase):
    def test_media(self):
        self.assertEqual(media([1, 2, 3]), 2)

    def test_mediana_impar(self):
        self.assertEqual(mediana([3, 1, 2]), 2)


if __name__ == "__main__":
    unittest.main()
