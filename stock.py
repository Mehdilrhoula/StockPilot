"""Journal de stock et prévision adaptative sur les jours complets."""
from datetime import date, timedelta
from math import ceil
import sqlite3


def demand(series):
    """Sélection du lissage qui minimise l'erreur absolue à un jour."""
    if len(series) < 7:
        return None
    estimates = []
    for alpha in (0.15, 0.35, 0.6, 0.85):
        forecast, error = series[0], 0
        for observed in series[1:]:
            error += abs(observed - forecast)
            forecast += alpha * (observed - forecast)
        estimates.append((error, forecast))
    return round(min(estimates)[1], 3)


class Stock:
    def __init__(self, path=":memory:"):
        self.db = sqlite3.connect(path)
        self.db.executescript("""
            PRAGMA foreign_keys=ON;
            CREATE TABLE IF NOT EXISTS products(
                code TEXT PRIMARY KEY, title TEXT NOT NULL, delay INTEGER, created TEXT);
            CREATE TABLE IF NOT EXISTS moves(
                id INTEGER PRIMARY KEY, code TEXT REFERENCES products(code),
                day TEXT, delta INTEGER);
            CREATE INDEX IF NOT EXISTS history ON moves(code,day);
        """)

    def create(self, code, title, initial, delay, today=None, terms=None):
        code = code.strip().upper()
        if not code or not title.strip() or initial < 0 or not 1 <= delay <= 90:
            raise ValueError("Vérifiez la référence, le nom, le stock et le délai.")
        stamp = (today or date.today()).isoformat()
        try:
            with self.db:
                self.db.execute("INSERT INTO products VALUES(?,?,?,?)",
                                (code, title.strip(), delay, stamp))
                self.db.execute("INSERT INTO moves(code,day,delta) VALUES(?,?,?)",
                                (code, stamp, initial))
                if terms is not None:
                    self.db.execute("INSERT INTO terms VALUES(?,?,?,?,?)", (code, *terms))
        except sqlite3.IntegrityError as exc:
            raise ValueError("Référence déjà utilisée.") from exc

    def change(self, code, delta, today=None):
        if not isinstance(delta, int) or not delta:
            raise ValueError("Quantité incorrecte.")
        stamp = (today or date.today()).isoformat()
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            balance, last = self.db.execute(
                "SELECT SUM(delta), MAX(day) FROM moves WHERE code=?", (code,)).fetchone()
            if balance is None or stamp < last:
                raise ValueError("Référence inconnue ou date incohérente.")
            if balance + delta < 0:
                raise ValueError(f"Stock insuffisant · {balance} disponible(s).")
            self.db.execute("INSERT INTO moves(code,day,delta) VALUES(?,?,?)", (code, stamp, delta))

    def inventory(self, today=None):
        today = today or date.today()
        rows = self.db.execute("""
            SELECT code,title,delay,created,SUM(delta)
            FROM products JOIN moves USING(code) GROUP BY code ORDER BY title
        """)
        for code, title, delay, created, balance in rows:
            start = max(today - timedelta(days=28), date.fromisoformat(created) + timedelta(days=1))
            sales = dict(self.db.execute("""
                SELECT day,-SUM(delta) FROM moves
                WHERE code=? AND delta<0 AND day>=? AND day<? GROUP BY day
            """, (code, start.isoformat(), today.isoformat())))
            series = [sales.get((start + timedelta(days=i)).isoformat(), 0)
                      for i in range((today - start).days)]
            rate = demand(series)
            order = None if rate is None else max(0, ceil(rate * (delay + 2)) - balance)
            yield code, title, balance, delay, rate, order

    def history(self, code):
        return self.db.execute(
            "SELECT day,delta FROM moves WHERE code=? ORDER BY id DESC LIMIT 20", (code,)).fetchall()


def demo():
    stock = Stock()
    today = date.today()
    for code, name, daily, left, delay in [
        ("CX-012", "Café de spécialité", 6, 9, 4), ("TH-084", "Thé vert jasmin", 2, 36, 5),
        ("LT-210", "Lait d’avoine", 8, 24, 3), ("FL-901", "Filtres papier", 1, 45, 7),
        ("CH-101", "Chocolat noir", 3, 0, 3)]:
        stock.create(code, name, daily * 14 + left, delay, today - timedelta(days=15))
        for days in range(14, 0, -1):
            stock.change(code, -daily, today - timedelta(days=days))
    return stock
