import unittest
from emissor import Emissor


class T(unittest.TestCase):
    def test_basico(self):
        e, v = Emissor(), []
        e.on('x', v.append)
        e.emit('x', 1)
        self.assertEqual(v, [1])
