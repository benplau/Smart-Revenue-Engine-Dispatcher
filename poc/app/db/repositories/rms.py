from typing import Any, Dict, List, Optional

from app.db.database import get_db_connection


def list_rms(segment_pool: Optional[str] = None) -> List[Dict[str, Any]]:
    conn = get_db_connection()
    cursor = conn.cursor()
    if segment_pool:
        cursor.execute(
            "SELECT * FROM rms WHERE segment_pool = ? ORDER BY id",
            (segment_pool,),
        )
    else:
        cursor.execute("SELECT * FROM rms ORDER BY id")
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows


def get_rm(rm_id: int) -> Optional[Dict[str, Any]]:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM rms WHERE id = ?", (rm_id,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def get_active_load(rm_id: int) -> int:
    """Count leads currently in Assigned or In Progress status for this RM."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT COUNT(*) AS load FROM sales_leads
        WHERE assigned_rm_id = ? AND status IN ('assigned', 'in_progress')
        """,
        (rm_id,),
    )
    row = cursor.fetchone()
    conn.close()
    return int(row["load"] or 0)
