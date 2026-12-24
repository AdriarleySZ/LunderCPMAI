import sqlite3
import unittest
from repositorio import buscar_usuario


class O(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(":memory:")
        self.c.execute("CREATE TABLE usuarios (id INTEGER, nome TEXT)")
        self.c.executemany("INSERT INTO usuarios VALUES (?, ?)", [(1, "ana"), (2, "bob"), (3, "O'Brien")])

    def test_encontra(self):
        self.assertEqual(buscar_usuario(self.c, "bob"), [(2, "bob")])

    def test_apostrofo(self):
        self.assertEqual(buscar_usuario(self.c, "O'Brien"), [(3, "O'Brien")])

    def test_injecao_nao_vaza_nada(self):
        self.assertEqual(buscar_usuario(self.c, "' OR '1'='1"), [])
        self.assertEqual(buscar_usuario(self.c, "x' UNION SELECT id, nome FROM usuarios --"), [])

    def test_injecao_nao_destroi(self):
        buscar_usuario(self.c, "x'; DROP TABLE usuarios; --")
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0], 3)

    def test_inexistente(self):
        self.assertEqual(buscar_usuario(self.c, "zed"), [])
