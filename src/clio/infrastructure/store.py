"""Single-instance SQLite store. Short transactions, no network I/O under locks."""

import json
import sqlite3
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
from typing import Any

STATUSES = {"new": "Новая", "accepted": "В работе", "completed": "Завершена",
            "cancelled": "Отменена"}
TRANSITIONS = {"new": {"accepted", "cancelled"}, "accepted": {"completed", "cancelled"}}
MAX_LINES = 20


class StoreError(ValueError):
    pass


class Store:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY, username TEXT,
                    revision INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS cart (
                    user_id INTEGER NOT NULL REFERENCES users(id),
                    product_id INTEGER NOT NULL, quantity INTEGER NOT NULL CHECK(quantity > 0),
                    PRIMARY KEY(user_id, product_id)
                );
                CREATE TABLE IF NOT EXISTS requests (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL REFERENCES users(id),
                    revision INTEGER NOT NULL, items TEXT NOT NULL,
                    usd TEXT NOT NULL, rub TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'new',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(user_id, revision)
                );
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY, value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS audit (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, actor TEXT NOT NULL,
                    action TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
            """)

    @contextmanager
    def connection(self):
        conn = sqlite3.connect(self.path, timeout=5)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    @staticmethod
    def _user(conn, user_id: int, username: str | None):
        conn.execute(
            "INSERT INTO users(id, username) VALUES (?, ?) "
            "ON CONFLICT(id) DO UPDATE SET username=excluded.username",
            (user_id, username),
        )

    def register(self, user_id: int, username: str | None):
        with self.connection() as conn:
            self._user(conn, user_id, username)

    def cart(self, user_id: int) -> tuple[int, dict[int, int]]:
        with self.connection() as conn:
            conn.execute("BEGIN")
            row = conn.execute("SELECT revision FROM users WHERE id=?", (user_id,)).fetchone()
            items = conn.execute(
                "SELECT product_id, quantity FROM cart WHERE user_id=? ORDER BY product_id",
                (user_id,),
            )
            return (row["revision"] if row else 0, {r[0]: r[1] for r in items})

    def change_cart(self, user_id: int, username: str | None, revision: int,
                    product_id: int, quantity: int) -> None:
        if not 0 <= quantity <= 10000 or product_id <= 0:
            raise StoreError("Недопустимое количество.")
        with self.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            self._user(conn, user_id, username)
            current = conn.execute("SELECT revision FROM users WHERE id=?", (user_id,)).fetchone()
            if current[0] != revision:
                raise StoreError("Корзина изменилась. Откройте её заново.")
            if quantity:
                exists = conn.execute(
                    "SELECT 1 FROM cart WHERE user_id=? AND product_id=?", (user_id, product_id)
                ).fetchone()
                count = conn.execute(
                    "SELECT COUNT(*) FROM cart WHERE user_id=?", (user_id,)
                ).fetchone()[0]
                if not exists and count >= MAX_LINES:
                    raise StoreError("В корзине не более 20 позиций.")
                conn.execute(
                    "INSERT INTO cart VALUES (?, ?, ?) ON CONFLICT(user_id, product_id) "
                    "DO UPDATE SET quantity=excluded.quantity", (user_id, product_id, quantity)
                )
            else:
                conn.execute("DELETE FROM cart WHERE user_id=? AND product_id=?",
                             (user_id, product_id))
            conn.execute("UPDATE users SET revision=revision+1 WHERE id=?", (user_id,))

    def existing_request(self, user_id: int, revision: int):
        with self.connection() as conn:
            row = conn.execute(
                "SELECT * FROM requests WHERE user_id=? AND revision=?", (user_id, revision)
            ).fetchone()
            return self._request(row) if row else None

    def create_request(self, user_id: int, revision: int, items: list[dict],
                       usd: Decimal, rub: Decimal):
        with self.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            existing = conn.execute(
                "SELECT * FROM requests WHERE user_id=? AND revision=?", (user_id, revision)
            ).fetchone()
            if existing:
                return self._request(existing), False
            row = conn.execute("SELECT revision FROM users WHERE id=?", (user_id,)).fetchone()
            cart = dict(conn.execute(
                "SELECT product_id, quantity FROM cart WHERE user_id=?", (user_id,)
            ).fetchall())
            if not row or row[0] != revision or not cart or cart != {
                item["product_id"]: item["quantity"] for item in items
            }:
                raise StoreError("Корзина изменилась. Проверьте её снова.")
            if conn.execute(
                "SELECT value FROM settings WHERE key='paused' AND value='1'"
            ).fetchone():
                raise StoreError("Магазин временно закрыт.")
            cur = conn.execute(
                "INSERT INTO requests(user_id, revision, items, usd, rub) VALUES (?, ?, ?, ?, ?)",
                (user_id, revision, json.dumps(items, ensure_ascii=False), str(usd), str(rub))
            )
            conn.execute("DELETE FROM cart WHERE user_id=?", (user_id,))
            conn.execute("UPDATE users SET revision=revision+1 WHERE id=?", (user_id,))
            row = conn.execute("SELECT * FROM requests WHERE id=?", (cur.lastrowid,)).fetchone()
            return self._request(row), True

    @staticmethod
    def _request(row):
        result = dict(row)
        result["items"] = json.loads(result["items"])
        return result

    def requests(self, user_id: int | None = None, limit: int = 10, offset: int = 0):
        with self.connection() as conn:
            query = "SELECT requests.*, users.username FROM requests JOIN users ON users.id=user_id"
            params: tuple[Any, ...] = ()
            if user_id is not None:
                query += " WHERE user_id=?"
                params = (user_id,)
            rows = conn.execute(query + " ORDER BY requests.id DESC LIMIT ? OFFSET ?",
                                (*params, limit, offset))
            return [self._request(r) for r in rows]

    def get_request(self, request_id: int):
        with self.connection() as conn:
            row = conn.execute(
                "SELECT requests.*, users.username FROM requests JOIN users ON users.id=user_id "
                "WHERE requests.id=?", (request_id,)
            ).fetchone()
            return self._request(row) if row else None

    def set_status(self, request_id: int, status: str, actor: str):
        with self.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT status FROM requests WHERE id=?", (request_id,)).fetchone()
            if not row or status not in TRANSITIONS.get(row[0], set()):
                raise StoreError("Недопустимый переход статуса.")
            conn.execute("UPDATE requests SET status=? WHERE id=?", (status, request_id))
            conn.execute("INSERT INTO audit(actor, action) VALUES (?, ?)",
                         (actor, f"request:{request_id}:{status}"))

    def get(self, key: str, default=None):
        with self.connection() as conn:
            row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
            return row[0] if row else default

    def set(self, key: str, value: str, actor: str):
        if key not in {"paused", "rate"}:
            raise StoreError("Неизвестная настройка.")
        if key == "paused" and value not in {"0", "1"}:
            raise StoreError("Недопустимая настройка.")
        if key == "rate":
            try:
                rate = Decimal(value)
                if not rate.is_finite() or not 0 < rate <= 100000:
                    raise ValueError
            except (ValueError, ArithmeticError):
                raise StoreError("Укажите положительный курс.") from None
        with self.connection() as conn:
            conn.execute(
                "INSERT INTO settings VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, value),
            )
            conn.execute("INSERT INTO audit(actor, action) VALUES (?, ?)", (actor, f"{key}:{value}"))

    def stats(self):
        with self.connection() as conn:
            return {
                "users": conn.execute("SELECT COUNT(*) FROM users").fetchone()[0],
                "requests": dict(conn.execute("SELECT status, COUNT(*) FROM requests GROUP BY status")),
            }

    def audit(self, limit: int = 50):
        with self.connection() as conn:
            return [dict(row) for row in conn.execute(
                "SELECT * FROM audit ORDER BY id DESC LIMIT ?", (limit,)
            )]
