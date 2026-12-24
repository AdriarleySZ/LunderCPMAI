import unittest
from estatistica import media, mediana


class Oculto(unittest.TestCase):
    def test_media_vazia(self):
        self.assertEqual(media([]), 0.0)

    def test_media_float(self):
        self.assertAlmostEqual(media([1, 2]), 1.5)

    def test_mediana_par(self):
        self.assertEqual(mediana([4, 1, 3, 2]), 2.5)

    def test_mediana_vazia(self):
        with self.assertRaises(ValueError):
            mediana([])

    def test_mediana_um(self):
        self.assertEqual(mediana([7]), 7)

    def test_nao_muda_entrada(self):
        v = [3, 1, 2]
        mediana(v)
        self.assertEqual(v, [3, 1, 2])


if __name__ == "__main__":
    unittest.main()
