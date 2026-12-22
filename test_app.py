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
