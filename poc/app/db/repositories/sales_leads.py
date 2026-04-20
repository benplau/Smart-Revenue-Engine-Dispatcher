import json
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from app.db.database import get_db_connection


def _hydrate(row) -> Dict[str, Any]:
    return dict(row)


def list_sales_leads(
    role: str = "manager",
    rm_id: Optional[int] = None,
    campaign_id: Optional[int] = None,
    status: Optional[str] = None,
) -> List[Dict[str, Any]]:
    sql = """
        SELECT sl.*,
               c.name AS client_name,
               c.segment AS client_segment,
               c.industry AS client_industry,
               cp.name AS campaign_name,
               cp.status AS campaign_status,
               r.name AS rm_name,
               CASE
                 WHEN sl.dispatch_channel = 'CCC' THEN 'Call Centre (CCC)'
                 WHEN r.name IS NOT NULL THEN r.name
                 ELSE NULL
               END AS assigned_to_label
        FROM sales_leads sl
        JOIN clients c ON c.id = sl.client_id
        JOIN campaigns cp ON cp.id = sl.campaign_id
        LEFT JOIN rms r ON r.id = sl.assigned_rm_id
        WHERE 1=1
    """
    params: List[Any] = []
    if role == "rm" and rm_id:
        sql += " AND sl.assigned_rm_id = ?"
        params.append(rm_id)
    if campaign_id:
        sql += " AND sl.campaign_id = ?"
        params.append(campaign_id)
    if status:
        sql += " AND sl.status = ?"
        params.append(status)
    sql += " ORDER BY sl.id DESC"

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(sql, tuple(params))
    rows = [_hydrate(r) for r in cursor.fetchall()]
    conn.close()
    return rows


def get_sales_lead(lead_id: int) -> Optional[Dict[str, Any]]:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT sl.*, c.name AS client_name, c.segment AS client_segment,
               c.industry AS client_industry, c.location AS client_location,
               c.annual_revenue_hkd AS client_annual_revenue_hkd,
               c.employee_count AS client_employee_count,
               c.credit_rating AS client_credit_rating,
               c.existing_products AS client_existing_products,
               c.description AS client_description,
               cp.name AS campaign_name, cp.status AS campaign_status,
               cp.business_case_json AS campaign_business_case_json,
               cp.selection_criteria AS campaign_selection_criteria,
               r.name AS rm_name,
               CASE
                 WHEN sl.dispatch_channel = 'CCC' THEN 'Call Centre (CCC)'
                 WHEN r.name IS NOT NULL THEN r.name
                 ELSE NULL
               END AS assigned_to_label
        FROM sales_leads sl
        JOIN clients c ON c.id = sl.client_id
        JOIN campaigns cp ON cp.id = sl.campaign_id
        LEFT JOIN rms r ON r.id = sl.assigned_rm_id
        WHERE sl.id = ?
        """,
        (lead_id,),
    )
    row = cursor.fetchone()
    if not row:
        conn.close()
        return None
    lead = _hydrate(row)
    cursor.execute(
        """
        SELECT p.* FROM products p
        JOIN campaign_products cp ON cp.product_id = p.id
        WHERE cp.campaign_id = ?
        """,
        (lead["campaign_id"],),
    )
    lead["campaign_products"] = [dict(r) for r in cursor.fetchall()]
    cursor.execute(
        "SELECT * FROM sales_lead_notes WHERE sales_lead_id = ? ORDER BY id",
        (lead_id,),
    )
    lead["notes"] = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return lead


def create_sales_lead(data: Dict[str, Any]) -> int:
    sla_due = datetime.utcnow() + timedelta(days=int(data.get("sla_days", 14)))
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        INSERT INTO sales_leads (
            campaign_id, client_id, assigned_rm_id, dispatch_channel, status,
            lead_score, score_rationale, lead_insight, client_background, sla_due_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            int(data["campaign_id"]),
            int(data["client_id"]),
            data.get("assigned_rm_id"),
            data.get("dispatch_channel"),
            data.get("status", "unassigned"),
            float(data.get("lead_score", 0.0)),
            data.get("score_rationale", ""),
            data.get("lead_insight", ""),
            data.get("client_background", ""),
            sla_due.isoformat(),
        ),
    )
    lead_id = int(cursor.lastrowid)
    conn.commit()
    conn.close()
    return lead_id


def update_sales_lead(lead_id: int, data: Dict[str, Any]) -> None:
    allowed = {
        "assigned_rm_id",
        "dispatch_channel",
        "status",
        "lead_score",
        "score_rationale",
        "lead_insight",
        "client_background",
        "outcome_note",
    }
    sets = []
    params: List[Any] = []
    for k, v in data.items():
        if k in allowed:
            sets.append(f"{k} = ?")
            params.append(v)
    if not sets:
        return
    sets.append("updated_at = ?")
    params.append(datetime.utcnow().isoformat())
    params.append(lead_id)

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(f"UPDATE sales_leads SET {', '.join(sets)} WHERE id = ?", tuple(params))
    conn.commit()
    conn.close()


def delete_sales_lead(lead_id: int) -> bool:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM sales_lead_notes WHERE sales_lead_id = ?", (lead_id,))
    cursor.execute("DELETE FROM sales_lead_events WHERE sales_lead_id = ?", (lead_id,))
    cursor.execute("DELETE FROM sales_leads WHERE id = ?", (lead_id,))
    deleted = cursor.rowcount > 0
    conn.commit()
    conn.close()
    return deleted


def add_event(lead_id: int, event_type: str, payload: Dict[str, Any]) -> None:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO sales_lead_events (sales_lead_id, event_type, event_payload) VALUES (?, ?, ?)",
        (lead_id, event_type, json.dumps(payload, default=str)),
    )
    conn.commit()
    conn.close()


def add_note(lead_id: int, note_text: str, author: str = "rm") -> int:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO sales_lead_notes (sales_lead_id, author, note_text) VALUES (?, ?, ?)",
        (lead_id, author, note_text),
    )
    note_id = int(cursor.lastrowid)
    conn.commit()
    conn.close()
    return note_id


def update_note(note_id: int, note_text: str) -> None:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE sales_lead_notes SET note_text = ?, updated_at = ? WHERE id = ?",
        (note_text, datetime.utcnow().isoformat(), note_id),
    )
    conn.commit()
    conn.close()


def delete_note(note_id: int) -> None:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM sales_lead_notes WHERE id = ?", (note_id,))
    conn.commit()
    conn.close()
