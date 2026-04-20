from typing import Any, Dict, List, Optional

from app.db.database import get_db_connection


def list_clients(limit: Optional[int] = None) -> List[Dict[str, Any]]:
    conn = get_db_connection()
    cursor = conn.cursor()
    sql = "SELECT * FROM clients ORDER BY id"
    if limit:
        sql += f" LIMIT {int(limit)}"
    cursor.execute(sql)
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows


def get_client(client_id: int) -> Optional[Dict[str, Any]]:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM clients WHERE id = ?", (client_id,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def run_select(sql: str, params: Optional[tuple] = None) -> List[Dict[str, Any]]:
    """Execute a read-only SELECT and return list of dict rows."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(sql, params or ())
        rows = [dict(r) for r in cursor.fetchall()]
    finally:
        conn.close()
    return rows
