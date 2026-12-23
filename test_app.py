import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from app import QApplication, QMessageBox, Window, sample


class Workflow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.planner = sample()
        self.addCleanup(self.planner.db.close)
        self.window = Window(self.planner, True)
        self.addCleanup(self.window.close)

    def test_scan(self):
        w = self.window
        w.search.setText("lt-210")
        w.move_units(-1)
        self.assertEqual(w.selected().units, 23)
        w.search.setText("inconnu")
        w.move_units(-1)
        self.assertIsNone(w.selected())

    def test_scenario(self):
        w = self.window
        before = sum(x.missed for x in w.plan)
        w.scenario.setValue(130)
        self.assertGreater(sum(x.missed for x in w.plan), before)
        w.budget.setValue(0)
        self.assertFalse(w.confirm.isEnabled())

    @patch.object(QMessageBox, "question", return_value=QMessageBox.Yes)
    def test_purchase(self, _):
        w = self.window
        w.commit()
        self.assertEqual(w.budget.value(), 3.80)
        self.assertEqual(w.deliveries.count(), 3)
        w.arrive()
        self.assertEqual(w.deliveries.count(), 2)

    @patch.object(QMessageBox, "question", return_value=QMessageBox.Yes)
    def test_split(self, _):
        from PySide6.QtCore import QTimer
        w = self.window
        w.commit()
        key, code, units, _, _ = w.pending[0]
        before = next(x.units for x in w.items if x.code == code)

        def partial():
            dialog = self.app.activeModalWidget()
            dialog.quantity.setValue(2)
            dialog.eta.setDate(dialog.eta.date().addDays(3))
            dialog.confirm.click()

        QTimer.singleShot(0, partial)
        w.split()
        self.assertEqual(next(x.units for x in w.items if x.code == code), before + 2)
        self.assertEqual(next(r[2] for r in w.pending if r[0] == key), units - 2)

    def test_efficient_plans(self):
        from tradeoff import Tradeoff
        from purchasing import optimize
        w = self.window
        dialog = Tradeoff(w.items, w.limit, w.stress, w)
        self.assertEqual(dialog.cost, 25950)
        self.assertIn("3,60 €", dialog.delta.text())
        self.assertIn("-2", dialog.delta.text())
        gains = [dialog.frontier[cost][0] for cost in dialog.costs]
        self.assertEqual(gains, sorted(set(gains)))
        for cost in dialog.costs[::5]:
            plan = optimize(w.items, cost, w.stress)
            self.assertEqual(sum(o.protected for o in plan), dialog.frontier[cost][0])
        dialog.close()

    def test_preview_is_not_an_order(self):
        from PySide6.QtCore import QTimer
        w = self.window
        QTimer.singleShot(0, lambda: self.app.activeModalWidget().apply.click())
        w.compare_plans()
        self.assertEqual(w.limit, 25950)
        self.assertFalse(w.planner.pending())
