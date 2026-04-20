from typing import Any, Dict, List, Optional

from app.db.database import get_db_connection


def list_products() -> List[Dict[str, Any]]:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM products ORDER BY id")
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows


def get_product(product_id: int) -> Optional[Dict[str, Any]]:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM products WHERE id = ?", (product_id,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def get_products_by_ids(ids: List[int]) -> List[Dict[str, Any]]:
    if not ids:
        return []
    placeholders = ",".join("?" for _ in ids)
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(f"SELECT * FROM products WHERE id IN ({placeholders})", tuple(ids))
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows
