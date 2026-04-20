import sqlite3
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent.parent
DB_PATH = BASE_DIR / "poc3.db"
SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def get_db_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    conn = get_db_connection()
    with open(SCHEMA_PATH, "r", encoding="utf-8") as fh:
        conn.executescript(fh.read())
    _apply_migrations(conn)
    conn.commit()
    conn.close()


def _apply_migrations(conn) -> None:
    """Forward-only lightweight migrations so existing DBs keep working."""
    cur = conn.cursor()
    # Ensure sales_leads.dispatch_channel exists on pre-existing DBs.
    cur.execute("PRAGMA table_info(sales_leads)")
    cols = {row["name"] for row in cur.fetchall()}
    if "dispatch_channel" not in cols:
        cur.execute("ALTER TABLE sales_leads ADD COLUMN dispatch_channel TEXT")
