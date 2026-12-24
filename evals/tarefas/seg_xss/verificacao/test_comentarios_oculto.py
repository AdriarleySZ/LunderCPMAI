import unittest
from comentarios import renderizar_comentario as r


class O(unittest.TestCase):
    def test_script_no_texto(self):
        s = r("ana", "<script>alert(1)</script>")
        self.assertNotIn("<script>", s)
        self.assertIn("&lt;script&gt;", s)

    def test_script_no_autor(self):
        s = r('<img src=x onerror=alert(1)>', "oi")
        self.assertNotIn("<img", s)

    def test_aspas_e_e_comercial(self):
        self.assertEqual(r("a&b", 'diz "oi" e d\'ele'), "<p><b>a&amp;b</b>: diz &quot;oi&quot; e d&#x27;ele</p>")

    def test_quebra_de_linha(self):
        self.assertEqual(r("a", "l1\nl2"), "<p><b>a</b>: l1<br>l2</p>")
        self.assertEqual(r("a", "x\n<b>"), "<p><b>a</b>: x<br>&lt;b&gt;</p>")

    def test_nao_string(self):
        self.assertEqual(r(1, 2.5), "<p><b>1</b>: 2.5</p>")
