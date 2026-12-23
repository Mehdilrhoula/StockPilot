"""StockPilot — gestion locale des achats et des réceptions."""
import sqlite3
import sys
from pathlib import Path
from datetime import date

from PySide6.QtCore import Qt, QLocale
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDialog, QDoubleSpinBox, QFormLayout, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QMessageBox, QPushButton, QSpinBox,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)
from tradeoff import Tradeoff
from delivery import Delivery
from purchasing import Purchases, optimize
from stock import Stock, demo


def money(value):
    return f"{value // 100},{value % 100:02} €"


def label(text, style=""):
    widget = QLabel(text)
    widget.setTextFormat(Qt.PlainText)
    widget.setObjectName(style)
    return widget


def number(value, minimum=1, maximum=999999, currency=False):
    box = QDoubleSpinBox() if currency else QSpinBox()
    box.setRange(minimum, maximum)
    if currency:
        box.setSuffix(" €")
    box.setValue(value)
    box.setKeyboardTracking(False)
    return box


def button(text, action, style=""):
    widget = QPushButton(text)
    widget.setObjectName(style)
    widget.clicked.connect(action)
    return widget


def row(*widgets):
    layout = QHBoxLayout()
    for widget in widgets:
        layout.addWidget(widget)
    return layout


def sample():
    planner = Purchases(demo())
    for sku, pack, price, margin in [
        ("CX-012", 6, 2850, 320), ("TH-084", 10, 1060, 95),
        ("LT-210", 12, 1440, 80), ("CH-101", 8, 1520, 195),
        ("FL-901", 20, 2300, 65)
    ]:
        planner.terms(sku, pack, price, margin)
    return planner


class Window(QWidget):
    def __init__(self, planner, preview=False):
        super().__init__()
        self.planner = planner
        self.setWindowTitle("StockPilot")
        self.setStyleSheet(Path(__file__).with_name("style.qss").read_text(encoding="utf8"))
        self.resize(1150, 750)
        root = QVBoxLayout(self)
        root.setContentsMargins(30, 25, 30, 25)
        root.setSpacing(16)
        heading = row(label("StockPilot", "brand"),
                      label("DÉMO   /   Épicerie" if preview else "Inventaire local", "tag"))
        heading.addStretch()
        self.compare = button("Comparer les budgets", self.compare_plans)
        heading.addWidget(self.compare)
        heading.addWidget(button("+ Nouvelle référence", self.create))
        root.addLayout(heading)
        root.addWidget(label("Plan d’achat   /   14 prochains jours", "title"))
        self.budget = number(250, 0, currency=True)
        self.scenario = number(100, 1, 300)
        self.scenario.setSuffix(" %")
        self.budget.valueChanged.connect(self.refresh)
        self.scenario.valueChanged.connect(self.refresh)
        self.confirm = button("Enregistrer le plan", self.commit, "accent")
        root.addLayout(row(label("Budget disponible"), self.budget, label("Demande / normale"),
                           self.scenario, self.confirm))
        self.stats = [label("", role) for role in ("stat", "margin", "missing")]
        root.addLayout(row(*self.stats))
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(
            ["Produit", "Stock", "Ventes / j", "Colis × unités", "Achat", "Manquants", "Rupture"])
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(46)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.itemSelectionChanged.connect(self.describe)
        root.addWidget(self.table)
        self.insight = label("", "hint")
        self.insight.setWordWrap(True)
        root.addWidget(self.insight)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Scanner ou saisir une référence")
        self.search.returnPressed.connect(self.find)
        self.quantity = number(1)
        root.addLayout(row(self.search, self.quantity, button("Sortie", lambda: self.move_units(-1)),
                           button("Entrée", lambda: self.move_units(1)), button("Journal", self.history)))
        self.deliveries = QComboBox()
        self.deliveries.setMinimumWidth(420)
        self.receive = button("Tout recevoir", self.arrive)
        root.addLayout(row(label("Livraisons"), self.deliveries, self.receive,
                           button("Partiel ou report", self.split)))
        self.refresh()

    def compare_plans(self):
        try:
            dialog = Tradeoff(self.items, self.limit, self.stress, self)
            if dialog.exec():
                self.budget.setValue(dialog.cost / 100)
        except ValueError as error:
            QMessageBox.warning(self, "Simulation", str(error))

    def create(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Nouvelle référence")
        form = QFormLayout(dialog)
        code, name = QLineEdit(), QLineEdit()
        qty, delay, pack, rate = number(0, 0), number(3, 1, 90), number(1), number(1, 0)
        cost, margin = number(10, .01, currency=True), number(1, .01, currency=True)
        for text, widget in [("Code", code), ("Produit", name), ("En stock", qty),
                             ("Délai en jours", delay), ("Unités par colis", pack),
                             ("Prix du colis", cost), ("Marge par unité", margin),
                             ("Ventes / jour avant 7 jours complets", rate)]:
            form.addRow(text, widget)
        form.addRow(button("Créer", dialog.accept, "accent"))
        if dialog.exec():
            try:
                sku = code.text().strip().upper()
                terms = (pack.value(), round(cost.value()*100),
                         round(margin.value()*100), rate.value())
                self.planner.stock.create(sku, name.text(), qty.value(), delay.value(), terms=terms)
            except (ValueError, sqlite3.Error) as error:
                QMessageBox.warning(self, "Création", str(error))
            self.refresh()

    def refresh(self):
        self.confirm.setEnabled(False)
        self.compare.setEnabled(False)
        self.items = []
        self.table.setRowCount(0)
        self.deliveries.clear()
        self.pending = self.planner.pending()
        for key, code, units, eta, cost in self.pending:
            note = " · à vérifier" if eta <= date.today().isoformat() else ""
            self.deliveries.addItem(f"{code}   ·   {units} unités   ·   {eta}   ·   commande {money(cost)}{note}", key)
        self.receive.setEnabled(bool(self.deliveries.count()))
        self.limit = round(self.budget.value()*100)
        self.stress = self.scenario.value()
        try:
            self.items = list(self.planner.supplies())
            self.plan = optimize(self.items, self.limit, self.stress)
        except ValueError as error:
            self.insight.setText(str(error))
            for stat in self.stats:
                stat.clear()
            return
        total = sum(o.cost for o in self.plan)
        self.confirm.setEnabled(total > 0)
        self.compare.setEnabled(bool(self.items))
        self.stats[0].setText("Achats proposés     " + money(total))
        self.stats[1].setText("Marge préservée     " + money(sum(o.protected for o in self.plan)))
        self.stats[2].setText(f"Ventes non servies     {sum(o.missed for o in self.plan)} unités")
        for i, (item, option) in enumerate(zip(self.items, self.plan)):
            self.table.insertRow(i)
            values = [item.title, item.units, f"{item.rate*self.stress/100:.1f}".replace(".", ","),
                      f"{option.packs} × {item.pack}", money(option.cost), option.missed,
                      f"J+{option.first_gap}" if option.first_gap else "—"]
            for j, value in enumerate(values):
                cell = QTableWidgetItem(str(value))
                if j:
                    cell.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(i, j, cell)
        if self.items:
            self.table.selectRow(0)
        else:
            self.insight.setText("Ajoutez une référence pour simuler votre premier achat.")

    def selected(self):
        index = self.table.currentRow()
        return self.items[index] if index >= 0 else None

    def describe(self):
        item = self.selected()
        if item:
            option = self.plan[self.table.currentRow()]
            self.insight.setText(
                f"{item.code}   /   Livraison à J+{item.delay}   ·   {money(item.price)} par colis"
                f"   ·   {money(item.margin)} de marge unitaire   ·   "
                f"{option.protected // item.margin} ventes préservées selon le scénario.")

    def find(self):
        code = self.search.text().strip().upper()
        for index, item in enumerate(self.items[:self.table.rowCount()]):
            if item.code == code:
                self.table.selectRow(index)
                self.search.clear()
                return
        self.table.setCurrentCell(-1, -1)
        self.insight.setText("Référence inconnue. Vérifiez le code.")

    def action(self, operation):
        try:
            operation()
        except (ValueError, sqlite3.Error) as error:
            QMessageBox.warning(self, "StockPilot", str(error))
        self.refresh()

    def move_units(self, direction):
        if self.search.text():
            self.find()
        item = self.selected()
        if item:
            self.action(lambda: self.planner.stock.change(item.code, direction*self.quantity.value()))
            self.search.setText(item.code)
            self.find()

    def history(self):
        item = self.selected()
        if item:
            lines = [f"{day}     {delta:+d}" for day, delta in self.planner.stock.history(item.code)]
            QMessageBox.information(self, "20 derniers mouvements", "\n".join(lines))

    def commit(self):
        if QMessageBox.question(self, "Enregistrer les livraisons attendues ?",
                                "Aucun fournisseur ne sera contacté. Le budget indique le montant "
                                "encore disponible pour de nouveaux achats.") == QMessageBox.Yes:
            total = sum(o.cost for o in self.plan)
            def apply():
                self.planner.confirm(self.items, self.limit, self.stress, self.plan)
                self.budget.setValue((self.limit-total)/100)
            self.action(apply)

    def split(self):
        index = self.deliveries.currentIndex()
        if index < 0:
            return
        row = self.pending[index]
        item = next((x for x in self.items if x.code == row[1]), None)
        dialog = Delivery(row, item, self.stress, self)
        if dialog.exec():
            self.action(lambda: self.planner.receive(
                row[0], dialog.quantity.value(), dialog.eta.date().toPython(), row))

    def arrive(self):
        key = self.deliveries.currentData()
        if key and QMessageBox.question(self, "Livraison reçue en totalité ?",
                                        self.deliveries.currentText()) == QMessageBox.Yes:
            row = self.pending[self.deliveries.currentIndex()]
            self.action(lambda: self.planner.receive(key, expected=row))


if __name__ == "__main__":
    QLocale.setDefault(QLocale("fr_FR"))
    app = QApplication(sys.argv)
    preview = "--demo" in sys.argv
    planner = sample() if preview else Purchases(Stock(Path.home() / "StockPilot.sqlite"))
    window = Window(planner, preview)
    window.show()
    app.exec()
    planner.db.close()
