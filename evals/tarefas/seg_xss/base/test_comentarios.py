import unittest
from comentarios import renderizar_comentario


class T(unittest.TestCase):
    def test_basico(self):
        self.assertEqual(renderizar_comentario('ana', 'oi'), '<p><b>ana</b>: oi</p>')
