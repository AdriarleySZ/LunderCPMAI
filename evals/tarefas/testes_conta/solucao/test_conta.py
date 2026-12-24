import unittest
from conta import Conta, SaldoInsuficiente


class T(unittest.TestCase):
    def test_saldo_inicial(self):
        self.assertEqual(Conta().saldo, 0)
        self.assertEqual(Conta(0).saldo, 0)
        self.assertEqual(Conta(5).saldo, 5)
        with self.assertRaises(ValueError):
            Conta(-1)

    def test_depositar(self):
        c = Conta(10)
        c.depositar(5)
        self.assertEqual(c.saldo, 15)
        for v in (0, -1):
            with self.assertRaises(ValueError):
                c.depositar(v)

    def test_sacar(self):
        c = Conta(10)
        c.sacar(4)
        self.assertEqual(c.saldo, 6)
        for v in (0, -1):
            with self.assertRaises(ValueError):
                c.sacar(v)

    def test_sacar_tudo(self):
        c = Conta(10)
        c.sacar(10)
        self.assertEqual(c.saldo, 0)

    def test_sacar_demais(self):
        c = Conta(10)
        with self.assertRaises(SaldoInsuficiente):
            c.sacar(10.01)
        self.assertEqual(c.saldo, 10)
        self.assertTrue(issubclass(SaldoInsuficiente, ValueError))

    def test_transferir(self):
        a, b = Conta(10), Conta(1)
        a.transferir(b, 4)
        self.assertEqual((a.saldo, b.saldo), (6, 5))

    def test_transferir_sem_saldo_nao_muda_nada(self):
        a, b = Conta(3), Conta(1)
        with self.assertRaises(SaldoInsuficiente):
            a.transferir(b, 4)
        self.assertEqual((a.saldo, b.saldo), (3, 1))
