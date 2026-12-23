from itertools import product
from random import Random
import unittest

from purchasing import Supply, Purchases, optimize, simulate, options
from stock import Stock


class PurchasingTests(unittest.TestCase):
    def test_delivery_cannot_undo_shortage(self):
        item = Supply("A", "A", 0, 4, 2, 10, 500, 60)
        self.assertEqual(simulate(item, 3), (6, 1))

    def test_greedy_fails(self):
        items = [Supply(str(i), "Produit", 0, 1, 1, 14, price, margin)
                 for i, (price, margin) in enumerate([(600, 10), (500, 8), (500, 8)])]
        self.assertEqual([x.packs for x in optimize(items, 1000)], [0, 1, 1])

    def test_compare_to_exhaustive_search(self):
        rng = Random(31)
        for _ in range(40):
            items = [Supply(str(i), "A", rng.randrange(10), rng.randint(1, 8), rng.random()*3,
                            rng.randint(2, 9), rng.randint(120, 400), rng.randint(30, 200))
                     for i in range(4)]
            budget = rng.randrange(1000)
            combos = product(*(options(item, budget, 130) for item in items))
            def score(plan):
                return sum(o.protected for o in plan), -sum(o.cost for o in plan)
            best = max(score(p) for p in combos if -score(p)[1] <= budget)
            self.assertEqual(score(optimize(items, budget, 130)), best)

    def test_receipt_and_stale_plan(self):
        stock = Stock()
        self.addCleanup(stock.db.close)
        planner = Purchases(stock)
        stock.create("A", "Café", 0, 1)
        planner.terms("A", 14, 100, 20, 1)
        items = list(planner.supplies())
        plan = optimize(items, 100)
        planner.confirm(items, 100, 100, plan)
        with self.assertRaises(ValueError):
            planner.confirm(items, 100, 100, plan)
        self.assertEqual(optimize(list(planner.supplies()), 100)[0].cost, 0)
        planner.receive(1)
        with self.assertRaises(ValueError):
            planner.receive(1)
        self.assertEqual(next(stock.inventory())[2], 14)

    def test_partial_delivery(self):
        from datetime import date, timedelta
        stock = Stock()
        self.addCleanup(stock.db.close)
        planner = Purchases(stock)
        stock.create("A", "Café", 0, 1)
        planner.terms("A", 14, 100, 20, 1)
        items = list(planner.supplies())
        planner.confirm(items, 100, 100, optimize(items, 100))
        original = planner.pending()[0]
        tomorrow = date.today() + timedelta(days=1)
        planner.receive(1, 4, tomorrow, original)
        self.assertEqual(next(planner.supplies()).arrivals, ((1, 10),))
        with self.assertRaises(ValueError):
            planner.receive(1, 4, tomorrow, original)
        for qty, eta in [(11, tomorrow), (-1, tomorrow), (2, date.today()), (0, tomorrow)]:
            with self.assertRaises(ValueError):
                planner.receive(1, qty, eta)
        planner.receive(1, 0, tomorrow + timedelta(days=7))
        self.assertEqual(next(planner.supplies()).units, 4)
        self.assertEqual(simulate(next(planner.supplies()), 0), (3, 5))
        planner.receive(1)
        self.assertEqual(next(planner.supplies()).units, 14)
        self.assertEqual(planner.pending(), [])
        self.assertEqual(stock.db.execute("SELECT SUM(units) FROM receipts").fetchone()[0], 14)
