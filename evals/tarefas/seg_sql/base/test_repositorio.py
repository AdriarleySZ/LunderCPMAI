import sqlite3
import unittest
from repositorio import buscar_usuario


class T(unittest.TestCase):
    def test_basico(self):
        c = sqlite3.connect(':memory:')
        c.execute('CREATE TABLE usuarios (id INTEGER, nome TEXT)')
        c.execute("INSERT INTO usuarios VALUES (1, 'ana')")
        self.assertEqual(buscar_usuario(c, 'ana'), [(1, 'ana')])
