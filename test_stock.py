import unittest
from stock import Stock, demo, demand


class Tests(unittest.TestCase):
    def setUp(self):
        self.stock = demo()
        self.addCleanup(self.stock.db.close)

    def test_orders(self):
        self.assertEqual(next(self.stock.inventory())[-1], 27)
        self.stock.change("CX-012", 27)
        self.assertEqual(next(self.stock.inventory())[-1], 0)

    def test_short_history(self):
        self.stock.create("001", "A", 0, 2)
        self.assertIsNone(next(self.stock.inventory())[-1])

    def test_overdraw(self):
        with self.assertRaises(ValueError):
            self.stock.change("CX-012", -10)
        self.assertEqual(next(self.stock.inventory())[2], 9)

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            self.stock.create(" cx-012 ", "A", 50, 2)

    def test_learning(self):
        self.assertEqual(demand([0]*10), 0)
        self.assertGreater(demand([2]*8 + [8]*6), 7)
