"""Comparer les solutions non dominées de la simulation de réassort."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QHeaderView, QLabel, QPushButton, QSlider, QTableWidget, QTableWidgetItem, QVBoxLayout,
)
from local_writer import Writer
from purchasing import efficient_plans


def euros(cents):
    sign = "−" if cents < 0 else ""
    return f"{sign}{abs(cents)//100},{abs(cents)%100:02} €"


class Tradeoff(QDialog):
    def __init__(self, items, budget, stress, parent=None):
        super().__init__(parent)
        self.items = items
        self.budget = budget
        cap = min(99999900, budget + max(10000, budget // 2))
        self.frontier = efficient_plans(items, cap, stress)
        self.costs = sorted(self.frontier)
        self.base = max(i for i, cost in enumerate(self.costs) if cost <= budget)
        self.setWindowTitle("StockPilot · Variantes du plan")
        self.resize(880, 710)
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 22, 26, 22)
        title = QLabel("Quel achat supplémentaire vaut la dépense ?")
        title.setObjectName("title")
        root.addWidget(title)
        root.addWidget(QLabel(f"Sur 14 jours   ·   Demande à {stress} %   ·   Budget {euros(budget)}"
                              f"   ·   Comparaison jusqu’à {euros(cap)}"))
        self.info = QLabel()
        self.info.setObjectName("stat")
        root.addWidget(self.info)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setAccessibleName("Paliers de marge croissante")
        self.slider.setRange(0, len(self.costs)-1)
        self.slider.setValue(min(self.base+1, self.slider.maximum()))
        root.addWidget(self.slider)
        self.delta = QLabel()
        self.delta.setObjectName("hint")
        self.delta.setWordWrap(True)
        root.addWidget(self.delta)
        self.table = QTableWidget(len(items), 5)
        self.table.setHorizontalHeaderLabels(["Produit", "Colis actuels", "Variante", "Achat", "Manquants"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        root.addWidget(self.table)
        self.writer = Writer()
        root.addWidget(self.writer)
        self.apply = QPushButton("Reporter le coût de la variante dans le budget")
        self.apply.setObjectName("accent")
        self.apply.clicked.connect(self.accept)
        root.addWidget(self.apply)
        self.slider.valueChanged.connect(self.refresh)
        self.refresh()

    def refresh(self):
        index = self.slider.value()
        self.cost = self.costs[index]
        gain, plan = self.frontier[self.cost]
        original, previous = self.frontier[self.costs[self.base]]
        missed = sum(o.missed for o in plan)
        self.info.setText(f"Palier {index+1} / {len(self.costs)}     ·     Achats {euros(self.cost)}"
                          f"     ·     Marge préservée {euros(gain)}     ·     Manquants {missed}")
        extra = self.cost - self.budget
        gap = (f"Budget supplémentaire requis   {euros(extra)}" if extra > 0 else
               f"Budget inutilisé   {euros(-extra)}")
        self.delta.setText(f"{gap}    /    Écart de marge estimée   {euros(gain-original)}"
                           f"    /    Variation des ventes servies   {sum(o.missed for o in previous)-missed:+d}")
        for i, (item, old, new) in enumerate(zip(self.items, previous, plan)):
            for j, value in enumerate((item.title, old.packs, new.packs, euros(new.cost), new.missed)):
                cell = QTableWidgetItem(str(value))
                if j:
                    cell.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(i, j, cell)
        if extra > 0:
            self.writer.prepare("Demander à un fournisseur si une remise sur volume est disponible.",
                                "Bonjour, proposez-vous un tarif dégressif pour une commande groupée ?")
        else:
            self.writer.prepare("Demander à un fournisseur de confirmer son délai de livraison.",
                                "Bonjour, pourriez-vous confirmer le délai de livraison avant commande ?")
