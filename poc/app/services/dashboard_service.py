"""Dashboard metric service - purely data-driven (no LLM)."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from app.db.database import get_db_connection


MAX_ACTIVE_LOAD = 10


def _active_load_by_rm(conn) -> Dict[int, int]:
    cur = conn.cursor()
    cur.execute(
        """
        SELECT assigned_rm_id AS rm_id, COUNT(*) AS active
        FROM sales_leads
        WHERE assigned_rm_id IS NOT NULL
          AND status IN ('assigned', 'in_progress')
        GROUP BY assigned_rm_id
        """
    )
    return {int(r["rm_id"]): int(r["active"]) for r in cur.fetchall()}


def _win_counts(conn, where: str = "", params: Optional[List[Any]] = None) -> Dict[str, int]:
    cur = conn.cursor()
    cur.execute(
        f"""
        SELECT
          SUM(CASE WHEN status = 'won' THEN 1 ELSE 0 END) AS won,
          SUM(CASE WHEN status = 'lost' THEN 1 ELSE 0 END) AS lost
        FROM sales_leads
        {('WHERE ' + where) if where else ''}
        """,
        tuple(params or []),
    )
    row = cur.fetchone()
    return {"won": int(row["won"] or 0), "lost": int(row["lost"] or 0)}


def metrics(role: str = "manager", rm_id: Optional[int] = None) -> Dict[str, Any]:
    conn = get_db_connection()
    cur = conn.cursor()

    # Utilisation: active (assigned+in_progress) over capacity.
    if role == "rm" and rm_id:
        cur.execute(
            """SELECT COUNT(*) AS active FROM sales_leads
               WHERE assigned_rm_id = ? AND status IN ('assigned','in_progress')""",
            (rm_id,),
        )
        active = int(cur.fetchone()["active"] or 0)
        total_capacity = MAX_ACTIVE_LOAD
    else:
        load_map = _active_load_by_rm(conn)
        cur.execute("SELECT COUNT(*) AS total FROM rms")
        total_rms = int(cur.fetchone()["total"] or 0)
        active = sum(load_map.values())
        total_capacity = total_rms * MAX_ACTIVE_LOAD
    utilisation_pct = round((active / total_capacity) * 100, 1) if total_capacity else 0

    # Win rate.
    if role == "rm" and rm_id:
        win = _win_counts(conn, "assigned_rm_id = ?", [rm_id])
    else:
        win = _win_counts(conn)
    closed = win["won"] + win["lost"]
    win_rate_pct = round((win["won"] / closed) * 100, 1) if closed else 0

    # Top campaigns - always global per spec.
    cur.execute(
        """
        SELECT c.id, c.name, c.status,
               COUNT(sl.id) AS total_leads,
               SUM(CASE WHEN sl.status='won' THEN 1 ELSE 0 END) AS won,
               SUM(CASE WHEN sl.status='lost' THEN 1 ELSE 0 END) AS lost
        FROM campaigns c
        LEFT JOIN sales_leads sl ON sl.campaign_id = c.id
        WHERE c.status IN ('approved')
        GROUP BY c.id
        ORDER BY won DESC, total_leads DESC
        LIMIT 5
        """
    )
    top_campaigns = []
    for row in cur.fetchall():
        total = int(row["total_leads"] or 0)
        won_count = int(row["won"] or 0)
        closed_count = won_count + int(row["lost"] or 0)
        top_campaigns.append({
            "id": row["id"],
            "name": row["name"],
            "total_leads": total,
            "won": won_count,
            "win_rate_pct": round((won_count / closed_count) * 100, 1) if closed_count else 0,
        })

    # Top RMs - always global per spec.
    cur.execute(
        """
        SELECT r.id, r.name, r.segment_pool,
               COUNT(sl.id) AS total,
               SUM(CASE WHEN sl.status='won' THEN 1 ELSE 0 END) AS won,
               SUM(CASE WHEN sl.status='lost' THEN 1 ELSE 0 END) AS lost
        FROM rms r
        LEFT JOIN sales_leads sl ON sl.assigned_rm_id = r.id
        GROUP BY r.id
        ORDER BY won DESC, total DESC
        LIMIT 5
        """
    )
    top_rms = []
    for row in cur.fetchall():
        won_count = int(row["won"] or 0)
        closed_count = won_count + int(row["lost"] or 0)
        top_rms.append({
            "id": row["id"],
            "name": row["name"],
            "segment_pool": row["segment_pool"],
            "total_leads": int(row["total"] or 0),
            "won": won_count,
            "win_rate_pct": round((won_count / closed_count) * 100, 1) if closed_count else 0,
        })

    conn.close()

    return {
        "role": role,
        "rm_id": rm_id,
        "utilisation_pct": utilisation_pct,
        "active_cases": active,
        "capacity": total_capacity,
        "win_rate_pct": win_rate_pct,
        "won": win["won"],
        "lost": win["lost"],
        "top_campaigns": top_campaigns,
        "top_rms": top_rms,
    }
