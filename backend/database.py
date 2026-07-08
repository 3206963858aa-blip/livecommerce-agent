"""
SQLite database initialization and connection management.
"""
import json
import sqlite3
import os
from datetime import datetime
from contextlib import contextmanager
from typing import Optional

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "livecommerce.db")


def get_db_path() -> str:
    return DB_PATH


@contextmanager
def get_connection():
    """Context manager for database connections."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_database():
    """Initialize database schema and seed data."""
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)

    with get_connection() as conn:
        cursor = conn.cursor()

        # Products table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                category TEXT NOT NULL,
                selling_points TEXT NOT NULL DEFAULT '[]',
                price REAL NOT NULL,
                original_price REAL NOT NULL,
                discount_rule TEXT NOT NULL DEFAULT '{}',
                stock INTEGER NOT NULL DEFAULT 0,
                target_audience TEXT NOT NULL DEFAULT '[]',
                precautions TEXT DEFAULT '',
                image_url TEXT DEFAULT '',
                created_at TEXT DEFAULT (datetime('now')),
                updated_at TEXT DEFAULT (datetime('now'))
            )
        """)

        # Sessions table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                product_ids TEXT NOT NULL DEFAULT '[]',
                status TEXT NOT NULL DEFAULT 'pending',
                audience_profile TEXT DEFAULT '',
                start_time TEXT,
                end_time TEXT,
                created_at TEXT DEFAULT (datetime('now'))
            )
        """)

        # Chat logs table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS chat_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER NOT NULL,
                timestamp TEXT DEFAULT (datetime('now')),
                user_name TEXT DEFAULT '',
                message TEXT NOT NULL,
                sentiment TEXT DEFAULT '中性',
                intent TEXT DEFAULT '',
                agent_type TEXT DEFAULT '',
                response TEXT DEFAULT '',
                tool_calls TEXT DEFAULT '[]',
                is_objection INTEGER DEFAULT 0,
                FOREIGN KEY (session_id) REFERENCES sessions(id)
            )
        """)

        # Tool call logs table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS tool_call_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER NOT NULL,
                chat_log_id INTEGER,
                tool_name TEXT NOT NULL,
                input_params TEXT NOT NULL DEFAULT '{}',
                output_result TEXT NOT NULL DEFAULT '{}',
                success INTEGER DEFAULT 1,
                timestamp TEXT DEFAULT (datetime('now')),
                FOREIGN KEY (session_id) REFERENCES sessions(id),
                FOREIGN KEY (chat_log_id) REFERENCES chat_logs(id)
            )
        """)

        # Review reports table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS review_reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER UNIQUE NOT NULL,
                generated_at TEXT DEFAULT (datetime('now')),
                high_freq_questions TEXT NOT NULL DEFAULT '[]',
                conversion_blockers TEXT NOT NULL DEFAULT '[]',
                suggestions TEXT NOT NULL DEFAULT '[]',
                sentiment_distribution TEXT NOT NULL DEFAULT '{}',
                tool_call_stats TEXT NOT NULL DEFAULT '{}',
                full_report TEXT DEFAULT '',
                next_plan TEXT DEFAULT '',
                FOREIGN KEY (session_id) REFERENCES sessions(id)
            )
        """)

        # Seed products if empty
        cursor.execute("SELECT COUNT(*) FROM products")
        if cursor.fetchone()[0] == 0:
            _seed_products(cursor)

        conn.commit()
    print(f"[DB] Database initialized at {DB_PATH}")


def _seed_products(cursor):
    """Seed initial product data from JSON file."""
    data_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
    products_file = os.path.join(data_dir, "products.json")

    if not os.path.exists(products_file):
        print("[DB] No seed products file found, skipping.")
        return

    with open(products_file, "r", encoding="utf-8") as f:
        products = json.load(f)

    for p in products:
        cursor.execute(
            """INSERT INTO products
               (id, name, category, selling_points, price, original_price,
                discount_rule, stock, target_audience, precautions, image_url)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                p["id"],
                p["name"],
                p["category"],
                json.dumps(p.get("selling_points", []), ensure_ascii=False),
                p["price"],
                p["original_price"],
                json.dumps(p.get("discount_rule", {}), ensure_ascii=False),
                p["stock"],
                json.dumps(p.get("target_audience", []), ensure_ascii=False),
                p.get("precautions", ""),
                p.get("image_url", ""),
            ),
        )
    print(f"[DB] Seeded {len(products)} products.")


if __name__ == "__main__":
    init_database()
