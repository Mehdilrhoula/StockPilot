"""Simulation d’une livraison fractionnée avant enregistrement."""
from dataclasses import replace
from datetime import date

from PySide6.QtCore import QDate
from PySide6.QtWidgets import QDateEdit, QDialog, QLabel, QPushButton, QSpinBox, QVBoxLayout

from purchasing import simulate


class Delivery(QDialog):
    def __init__(self, row, item, stress, parent=None):
        super().__init__(parent)
        self.setWindowTitle("StockPilot · Suivi de livraison")
        self.resize(540, 420)
        self.row, self.item, self.stress = row, item, stress
        key, code, units, eta, _ = row
        layout = QVBoxLayout(self)
        heading = QLabel(f"Commande {key}   ·   {code}   ·   {units} unités attendues")
        heading.setObjectName("title")
        layout.addWidget(heading)
        layout.addWidget(QLabel("Unités reçues aujourd’hui (0 pour un simple report)"))
        self.quantity = QSpinBox()
        self.quantity.setRange(0, units)
        layout.addWidget(self.quantity)
        layout.addWidget(QLabel("Nouvelle date du solde"))
        self.eta = QDateEdit()
        self.eta.setCalendarPopup(True)
        self.eta.setDisplayFormat("dd/MM/yyyy")
        self.eta.setMinimumDate(QDate.currentDate().addDays(1))
        self.eta.setDate(QDate.fromString(eta, "yyyy-MM-dd"))
        layout.addWidget(self.eta)
        self.summary = QLabel()
        self.summary.setObjectName("stat")
        layout.addWidget(self.summary)
        note = QLabel("Projection à 14 jours avec les seules commandes enregistrées. "
                      "Les achats proposés restent exclus.")
        note.setWordWrap(True)
        note.setObjectName("hint")
        layout.addWidget(note)
        self.confirm = QPushButton("Enregistrer la livraison")
        self.confirm.setObjectName("accent")
        self.confirm.clicked.connect(self.accept)
        layout.addWidget(self.confirm)
        cancel = QPushButton("Annuler")
        cancel.clicked.connect(self.reject)
        layout.addWidget(cancel)
        self.quantity.valueChanged.connect(self.refresh)
        self.eta.dateChanged.connect(self.refresh)
        self.refresh()

    def refresh(self):
        _, _, units, eta, _ = self.row
        received = self.quantity.value()
        remaining = units - received
        new_date = self.eta.date().toPython()
        self.eta.setEnabled(bool(remaining))
        self.confirm.setEnabled(bool(received) or eta != new_date.isoformat())
        detail = f"Solde à livrer   {remaining} unités"
        if self.item:
            arrivals = list(self.item.arrivals)
            old = ((date.fromisoformat(eta) - date.today()).days, units)
            if old in arrivals:
                arrivals.remove(old)
                if remaining:
                    arrivals.append(((new_date - date.today()).days, remaining))
                revised = replace(self.item, units=self.item.units + received, arrivals=tuple(arrivals))
                before, _ = simulate(self.item, 0, self.stress)
                after, gap = simulate(revised, 0, self.stress)
                detail += f"\nVentes non servies   {before} → {after} unités"
                detail += f"   ·   Rupture à J+{gap}" if gap else "   ·   Stock suffisant"
        self.summary.setText(detail)
