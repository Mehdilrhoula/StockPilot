"""Simulation journalière et allocation exacte sur un horizon de 14 jours."""
from dataclasses import dataclass
from datetime import date, timedelta
from math import ceil

HORIZON = 14


@dataclass(frozen=True)
class Supply:
    code: str
    title: str
    units: int
    delay: int
    rate: float
    pack: int
    price: int  # centimes par colis
    margin: int  # contribution par unité vendue, coût d'achat déjà déduit
    arrivals: tuple = ()


@dataclass(frozen=True)
class Option:
    packs: int
    cost: int
    missed: int
    first_gap: int | None
    protected: int


def simulate(item, packs, stress=100):
    """Les ventes perdues avant une livraison ne sont jamais récupérées."""
    balance = item.units
    gap, lost, previous = None, 0, 0
    for day in range(1, HORIZON + 1):
        balance += sum(qty for eta, qty in item.arrivals if eta == day)
        if day == item.delay:
            balance += packs * item.pack
        cumulative = ceil(round(day * item.rate * stress / 100, 6))
        needed = cumulative - previous
        previous = cumulative
        if needed > balance:
            lost += needed - balance
            gap = gap or day
        balance = max(0, balance - needed)
    return lost, gap


def options(item, budget, stress):
    initial, gap = simulate(item, 0, stress)
    yield Option(0, 0, initial, gap, 0)
    if item.delay > HORIZON:
        return
    limit = min(budget // item.price, ceil(initial / item.pack))
    if limit > 1000:
        raise ValueError("Plus de 1 000 colis pour une référence. Réduisez le budget.")
    previous = initial
    for packs in range(1, limit + 1):
        lost, gap = simulate(item, packs, stress)
        if lost == previous:
            break
        yield Option(packs, packs * item.price, lost, gap, (initial - lost) * item.margin)
        previous = lost


def efficient_plans(items, budget, stress=100):
    """Sac à dos à choix multiples. Éliminer les plans plus chers sans gain."""
    if budget < 0 or not 1 <= stress <= 300:
        raise ValueError("Budget ou scénario incorrect.")
    frontier = {0: (0, ())}
    for item in items:
        choices = list(options(item, budget, stress))
        if len(choices) * len(frontier) > 250000:
            raise ValueError("Trop de combinaisons. Réduisez le budget.")
        candidates = {}
        for spent, (gain, plan) in frontier.items():
            for option in choices:
                cost = spent + option.cost
                if cost > budget:
                    break
                score = gain + option.protected
                if cost not in candidates or score > candidates[cost][0]:
                    candidates[cost] = score, plan + (option,)
        best = -1
        frontier = {}
        for cost in sorted(candidates):
            if candidates[cost][0] > best:
                frontier[cost] = candidates[cost]
                best = candidates[cost][0]
    return frontier


def optimize(items, budget, stress=100):
    frontier = efficient_plans(items, budget, stress)
    return frontier[max(frontier)][1]


class Purchases:
    def __init__(self, stock):
        self.stock = stock
        self.db = stock.db
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS terms(
                code TEXT PRIMARY KEY REFERENCES products(code),
                pack INTEGER CHECK(pack>0), price INTEGER CHECK(price>0),
                margin INTEGER CHECK(margin>0), manual INTEGER CHECK(manual>=0));
            CREATE TABLE IF NOT EXISTS incoming(
                id INTEGER PRIMARY KEY, code TEXT REFERENCES products(code),
                qty INTEGER CHECK(qty>0), eta TEXT, cost INTEGER, received TEXT);
            CREATE TABLE IF NOT EXISTS receipts(
                delivery INTEGER REFERENCES incoming(id), day TEXT,
                units INTEGER CHECK(units>0));
            CREATE INDEX IF NOT EXISTS receipt_delivery ON receipts(delivery);
        """)

    def terms(self, code, pack, price, margin, manual=None):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO terms VALUES(?,?,?,?,?)",
                            (code, pack, price, margin, manual))

    def pending(self):
        return self.db.execute(
            """SELECT id, code, qty - COALESCE(SUM(units),0), eta, cost
               FROM incoming LEFT JOIN receipts ON delivery=id
               WHERE received IS NULL GROUP BY id ORDER BY eta,id"""
        ).fetchall()

    def supplies(self):
        today = date.today()
        terms = {row[0]: row[1:] for row in self.db.execute("SELECT * FROM terms")}
        pending = self.pending()
        for code, title, balance, delay, rate, _ in self.stock.inventory(today):
            if code not in terms:
                raise ValueError(f"Renseignez le conditionnement de {code}.")
            pack, price, margin, manual = terms[code]
            if rate is None:
                rate = manual
            if rate is None:
                raise ValueError(f"Estimation initiale nécessaire pour {code}.")
            arrivals = tuple(((date.fromisoformat(eta) - today).days, qty)
                             for _, sku, qty, eta, _ in pending if sku == code)
            yield Supply(code, title, balance, delay, rate, pack, price, margin, arrivals)

    def confirm(self, items, budget, stress, plan):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            current = list(self.supplies())
            if current != items or optimize(current, budget, stress) != plan:
                raise ValueError("Plan périmé. Relancez la simulation.")
            for item, choice in zip(items, plan):
                if choice.packs:
                    eta = date.today() + timedelta(days=item.delay)
                    self.db.execute("INSERT INTO incoming(code,qty,eta,cost) VALUES(?,?,?,?)",
                                    (item.code, choice.packs * item.pack, eta.isoformat(), choice.cost))

    def receive(self, key, units=None, eta=None, expected=None):
        """Zéro unité permet de reporter une livraison sans mouvement de stock."""
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            row = next((r for r in self.pending() if r[0] == key), None)
            if not row:
                raise ValueError("Réception déjà enregistrée.")
            if expected is not None and row != expected:
                raise ValueError("Livraison modifiée. Vérifiez le nouveau solde.")
            _, code, remaining, previous, _ = row
            if units is None:
                units = remaining
            if type(units) is not int or not 0 <= units <= remaining:
                raise ValueError("Quantité reçue incorrecte.")
            today = date.today()
            stamp = today.isoformat()
            if units < remaining:
                if type(eta) is not date or eta <= today:
                    raise ValueError("Indiquez une date future pour le solde.")
                if not units and eta.isoformat() == previous:
                    raise ValueError("Aucune modification de la livraison.")
                self.db.execute("UPDATE incoming SET eta=? WHERE id=?", (eta.isoformat(), key))
            else:
                self.db.execute("UPDATE incoming SET received=? WHERE id=?", (stamp, key))
            if units:
                self.db.execute("INSERT INTO moves(code,day,delta) VALUES(?,?,?)", (code, stamp, units))
                self.db.execute("INSERT INTO receipts VALUES(?,?,?)", (key, stamp, units))
