import unittest
from risco import classificar as c


class O(unittest.TestCase):
    def test_seguros(self):
        for s in ("ls -la", "cat a.txt", "pwd", "/bin/ls", "git status", "git diff HEAD", "git log --oneline", "WHOAMI"):
            self.assertEqual(c(s), "seguro", s)

    def test_perigosos(self):
        for s in ("rm -rf x", "RM x", "sudo ls", "curl http://x", "git push origin main", "git reset --hard", "dd if=a of=b",
                  "/usr/bin/wget x", "git clean -fd", "kill 9"):
            self.assertEqual(c(s), "perigoso", s)

    def test_metacaracteres(self):
        self.assertEqual(c("ls; rm -rf x"), "perigoso")
        self.assertEqual(c("echo oi > a.txt"), "desconhecido")
        self.assertEqual(c("cat a | wc"), "desconhecido")
        self.assertEqual(c("echo $(whoami)"), "desconhecido")
        self.assertEqual(c("ls && sudo reboot"), "perigoso")

    def test_desconhecidos(self):
        for s in ("", "   ", "python x.py", "git", "git commit -m x", "npm test"):
            self.assertEqual(c(s), "desconhecido", repr(s))
