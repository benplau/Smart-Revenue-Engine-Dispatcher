import json
from datetime import datetime
from typing import Any, Dict, List, Optional

from app.db.database import get_db_connection


def _hydrate(row) -> Dict[str, Any]:
    data = dict(row)
    for key in ("business_case_json", "criteria_rationale", "business_case_rationale"):
        raw = data.get(key)
        if raw:
            try:
                data[f"{key}_parsed"] = json.loads(raw)
            except Exception:
                data[f"{key}_parsed"] = None
    return data


def list_campaigns(status: Optional[str] = None) -> List[Dict[str, Any]]:
    conn = get_db_connection()
    cursor = conn.cursor()
    if status:
        cursor.execute("SELECT * FROM campaigns WHERE status = ? ORDER BY id DESC", (status,))
    else:
        cursor.execute("SELECT * FROM campaigns ORDER BY id DESC")
    campaigns = [_hydrate(r) for r in cursor.fetchall()]

    for campaign in campaigns:
        cursor.execute(
            """
            SELECT p.* FROM products p
            JOIN campaign_products cp ON cp.product_id = p.id
            WHERE cp.campaign_id = ?
            """,
            (campaign["id"],),
        )
        campaign["products"] = [dict(r) for r in cursor.fetchall()]

        # Aggregates for the list view.
        # target_client_count: number of sales leads generated (post-approval)
        # or matched_client_count (pre-approval preview).
        # assigned_case_count: leads currently routed to an RM or CCC (i.e.
        # status != 'unassigned').
        cursor.execute(
            """
            SELECT
              COUNT(*) AS total,
              SUM(CASE WHEN status != 'unassigned' THEN 1 ELSE 0 END) AS assigned
            FROM sales_leads WHERE campaign_id = ?
            """,
            (campaign["id"],),
        )
        agg = cursor.fetchone()
        total_leads = int(agg["total"] or 0)
        assigned = int(agg["assigned"] or 0)
        campaign["lead_count"] = total_leads
        campaign["assigned_case_count"] = assigned
        campaign["target_client_count"] = (
            total_leads if total_leads else int(campaign.get("matched_client_count") or 0)
        )
    conn.close()
    return campaigns


def get_campaign(campaign_id: int) -> Optional[Dict[str, Any]]:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM campaigns WHERE id = ?", (campaign_id,))
    row = cursor.fetchone()
    if not row:
        conn.close()
        return None
    campaign = _hydrate(row)
    cursor.execute(
        """
        SELECT p.* FROM products p
        JOIN campaign_products cp ON cp.product_id = p.id
        WHERE cp.campaign_id = ?
        """,
        (campaign_id,),
    )
    campaign["products"] = [dict(r) for r in cursor.fetchall()]
    cursor.execute(
        "SELECT * FROM campaign_approvals WHERE campaign_id = ? ORDER BY id",
        (campaign_id,),
    )
    campaign["approvals"] = [dict(r) for r in cursor.fetchall()]
    cursor.execute(
        """
        SELECT
          COUNT(*) AS total,
          SUM(CASE WHEN status != 'unassigned' THEN 1 ELSE 0 END) AS assigned
        FROM sales_leads WHERE campaign_id = ?
        """,
        (campaign_id,),
    )
    agg = cursor.fetchone()
    total_leads = int(agg["total"] or 0)
    campaign["lead_count"] = total_leads
    campaign["assigned_case_count"] = int(agg["assigned"] or 0)
    campaign["target_client_count"] = (
        total_leads if total_leads else int(campaign.get("matched_client_count") or 0)
    )
    conn.close()
    return campaign


def create_campaign(data: Dict[str, Any]) -> int:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        INSERT INTO campaigns (
            name, created_by_user, entry_mode,
            selection_criteria, criteria_rationale,
            generated_sql, matched_client_count,
            business_case_json, business_case_rationale,
            status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            data.get("name", "Untitled Campaign"),
            data.get("created_by_user", "product_user"),
            data.get("entry_mode", "blank"),
            data.get("selection_criteria", ""),
            data.get("criteria_rationale", "[]"),
            data.get("generated_sql", ""),
            data.get("matched_client_count", 0),
            data.get("business_case_json", "{}"),
            data.get("business_case_rationale", "[]"),
            data.get("status", "in_progress"),
        ),
    )
    new_id = int(cursor.lastrowid)
    for pid in data.get("product_ids", []) or []:
        cursor.execute(
            "INSERT INTO campaign_products (campaign_id, product_id) VALUES (?, ?)",
            (new_id, int(pid)),
        )
    conn.commit()
    conn.close()
    return new_id


def update_campaign(campaign_id: int, data: Dict[str, Any]) -> None:
    allowed = {
        "name",
        "entry_mode",
        "selection_criteria",
        "criteria_rationale",
        "generated_sql",
        "matched_client_count",
        "business_case_json",
        "business_case_rationale",
        "status",
        "approval_comment",
        "approved_by",
        "approved_at",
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
    params.append(campaign_id)

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(f"UPDATE campaigns SET {', '.join(sets)} WHERE id = ?", tuple(params))
    if "product_ids" in data and data["product_ids"] is not None:
        cursor.execute("DELETE FROM campaign_products WHERE campaign_id = ?", (campaign_id,))
        for pid in data["product_ids"]:
            cursor.execute(
                "INSERT INTO campaign_products (campaign_id, product_id) VALUES (?, ?)",
                (campaign_id, int(pid)),
            )
    conn.commit()
    conn.close()


def delete_campaign(campaign_id: int) -> bool:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM campaign_products WHERE campaign_id = ?", (campaign_id,))
    cursor.execute("DELETE FROM campaign_approvals WHERE campaign_id = ?", (campaign_id,))
    cursor.execute(
        "DELETE FROM sales_lead_notes WHERE sales_lead_id IN "
        "(SELECT id FROM sales_leads WHERE campaign_id = ?)",
        (campaign_id,),
    )
    cursor.execute(
        "DELETE FROM sales_lead_events WHERE sales_lead_id IN "
        "(SELECT id FROM sales_leads WHERE campaign_id = ?)",
        (campaign_id,),
    )
    cursor.execute("DELETE FROM sales_leads WHERE campaign_id = ?", (campaign_id,))
    cursor.execute("DELETE FROM campaigns WHERE id = ?", (campaign_id,))
    deleted = cursor.rowcount > 0
    conn.commit()
    conn.close()
    return deleted


def add_approval(campaign_id: int, decision: str, actor: str, comment: Optional[str]) -> None:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO campaign_approvals (campaign_id, decision, actor, comment) VALUES (?, ?, ?, ?)",
        (campaign_id, decision, actor, comment),
    )
    conn.commit()
    conn.close()


def get_past_campaign_outcomes(product_category: Optional[str] = None) -> List[Dict[str, Any]]:
    conn = get_db_connection()
    cursor = conn.cursor()
    if product_category:
        cursor.execute(
            "SELECT * FROM past_campaign_outcomes WHERE product_category = ? ORDER BY id DESC",
            (product_category,),
        )
    else:
        cursor.execute("SELECT * FROM past_campaign_outcomes ORDER BY id DESC")
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows


def get_market_trends(topic: Optional[str] = None) -> List[Dict[str, Any]]:
    conn = get_db_connection()
    cursor = conn.cursor()
    if topic:
        cursor.execute(
            "SELECT * FROM market_trends WHERE topic LIKE ? ORDER BY captured_at DESC",
            (f"%{topic}%",),
        )
    else:
        cursor.execute("SELECT * FROM market_trends ORDER BY captured_at DESC")
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows
