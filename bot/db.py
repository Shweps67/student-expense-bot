"""Работа с базой данных SQLite."""
import sqlite3
from contextlib import contextmanager
from datetime import datetime

from .config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    budget REAL
);
CREATE TABLE IF NOT EXISTS expenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    amount REAL NOT NULL,
    category TEXT NOT NULL,
    comment TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS limits (
    user_id INTEGER NOT NULL,
    category TEXT NOT NULL,
    amount REAL NOT NULL,
    PRIMARY KEY (user_id, category)
);
CREATE INDEX IF NOT EXISTS idx_expenses_user_date ON expenses (user_id, created_at);
"""

FMT = "%Y-%m-%d %H:%M:%S"


@contextmanager
def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    with connect() as c:
        c.executescript(SCHEMA)


# ---- бюджет ----
def set_budget(user_id: int, budget: float):
    with connect() as c:
        c.execute("INSERT INTO users (user_id, budget) VALUES (?, ?) "
                  "ON CONFLICT(user_id) DO UPDATE SET budget = excluded.budget", (user_id, budget))


def get_budget(user_id: int):
    with connect() as c:
        row = c.execute("SELECT budget FROM users WHERE user_id = ?", (user_id,)).fetchone()
    return row["budget"] if row else None


# ---- траты ----
def add_expense(user_id: int, amount: float, category: str, comment: str, dt: datetime) -> int:
    with connect() as c:
        cur = c.execute("INSERT INTO expenses (user_id, amount, category, comment, created_at) "
                        "VALUES (?, ?, ?, ?, ?)", (user_id, amount, category, comment, dt.strftime(FMT)))
        return cur.lastrowid


def get_expense(user_id: int, expense_id: int):
    with connect() as c:
        return c.execute("SELECT * FROM expenses WHERE id = ? AND user_id = ?",
                         (expense_id, user_id)).fetchone()


def delete_expense(user_id: int, expense_id: int) -> bool:
    with connect() as c:
        cur = c.execute("DELETE FROM expenses WHERE id = ? AND user_id = ?", (expense_id, user_id))
        return cur.rowcount > 0


def update_category(user_id: int, expense_id: int, category: str) -> bool:
    with connect() as c:
        cur = c.execute("UPDATE expenses SET category = ? WHERE id = ? AND user_id = ?",
                        (category, expense_id, user_id))
        return cur.rowcount > 0


def expenses_between(user_id: int, start: datetime, end: datetime):
    with connect() as c:
        return c.execute("SELECT * FROM expenses WHERE user_id = ? AND created_at >= ? AND created_at < ? "
                         "ORDER BY created_at", (user_id, start.strftime(FMT), end.strftime(FMT))).fetchall()


def last_expenses(user_id: int, n: int = 10):
    with connect() as c:
        return c.execute("SELECT * FROM expenses WHERE user_id = ? ORDER BY created_at DESC, id DESC LIMIT ?",
                         (user_id, n)).fetchall()


def sum_between(user_id: int, start: datetime, end: datetime, category: str = None) -> float:
    sql = "SELECT COALESCE(SUM(amount), 0) AS s FROM expenses WHERE user_id = ? AND created_at >= ? AND created_at < ?"
    args = [user_id, start.strftime(FMT), end.strftime(FMT)]
    if category:
        sql += " AND category = ?"
        args.append(category)
    with connect() as c:
        return c.execute(sql, args).fetchone()["s"]


def all_expenses(user_id: int):
    with connect() as c:
        return c.execute("SELECT * FROM expenses WHERE user_id = ? ORDER BY created_at", (user_id,)).fetchall()


# ---- лимиты по категориям ----
def set_limit(user_id: int, category: str, amount: float):
    with connect() as c:
        if amount <= 0:
            c.execute("DELETE FROM limits WHERE user_id = ? AND category = ?", (user_id, category))
        else:
            c.execute("INSERT INTO limits (user_id, category, amount) VALUES (?, ?, ?) "
                      "ON CONFLICT(user_id, category) DO UPDATE SET amount = excluded.amount",
                      (user_id, category, amount))


def get_limits(user_id: int) -> dict:
    with connect() as c:
        rows = c.execute("SELECT category, amount FROM limits WHERE user_id = ?", (user_id,)).fetchall()
    return {r["category"]: r["amount"] for r in rows}
