import unittest
from texto import slugify


class Basico(unittest.TestCase):
    def test_simples(self):
        self.assertEqual(slugify("Olá Mundo"), "ola-mundo")


if __name__ == "__main__":
    unittest.main()
