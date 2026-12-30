"""SQLite database setup and order operations.

Seeds sample orders ORD-1001 to ORD-1003 and provides get_order / process_refund.
Zero external DB installation — uses Python's built-in sqlite3.
"""

import os
import sqlite3
from typing import Optional

DB_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "orders.db")

# Sample seed orders
SEED_ORDERS = [
    ("ORD-1001", "delivered", "2024-01-10", 120.00, "Paid", "Standard"),
    ("ORD-1002", "shipped", "2024-01-12", 45.00, "Paid", "Express"),
    ("ORD-1003", "processing", "2024-01-14", 200.00, "Paid", "Overnight"),
]


def get_conn() -> sqlite3.Connection:
    """Open a connection to the SQLite database."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Create the orders table and seed sample data if the DB is empty."""
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = get_conn()
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS orders (
                order_id TEXT PRIMARY KEY,
                status TEXT NOT NULL,
                order_date TEXT NOT NULL,
                total REAL NOT NULL,
                payment_status TEXT NOT NULL,
                shipping_method TEXT NOT NULL
            )
            """
        )
        count = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
        if count == 0:
            conn.executemany(
                "INSERT INTO orders (order_id, status, order_date, total, payment_status, shipping_method) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                SEED_ORDERS,
            )
            conn.commit()
            print("[DB] Seeded sample orders ORD-1001 to ORD-1003")
        else:
            print("[DB] Database already initialized")
    finally:
        conn.close()


def get_order(order_id: str) -> Optional[dict]:
    """Fetch an order by ID. Returns a dict or None if not found."""
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT order_id, status, order_date, total, payment_status, shipping_method "
            "FROM orders WHERE order_id = ?",
            (order_id,),
        ).fetchone()
        if row is None:
            return None
        return dict(row)
    finally:
        conn.close()


def process_refund(order_id: str, amount: float) -> dict:
    """Process a refund for an order.

    In this demo the refund is recorded logically (no separate refunds table).
    Returns a dict with success flag and a message.
    """
    order = get_order(order_id)
    if order is None:
        return {"success": False, "message": f"Order {order_id} not found."}

    if amount <= 0:
        return {"success": False, "message": "Refund amount must be greater than zero."}

    if amount > order["total"]:
        return {
            "success": False,
            "message": f"Refund amount ${amount:.2f} exceeds order total ${order['total']:.2f}.",
        }

    print(f"[DB] Processing refund of ${amount:.2f} for order {order_id}")
    return {
        "success": True,
        "message": f"Refund of ${amount:.2f} for order {order_id} processed successfully.",
        "order_id": order_id,
        "amount": amount,
    }
