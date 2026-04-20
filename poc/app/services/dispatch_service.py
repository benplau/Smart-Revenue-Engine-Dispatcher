"""Manager-initiated dispatch for unassigned sales leads.

Routes each unassigned lead according to the client's segment:
  * BBRM / BBPM - dispatched via the RM Pool agent (respects the 10-lead cap).
  * Mass        - dispatched to the Call Centre ('CCC') - no RM workflow.

Leads that remain unassigned (e.g. every matching RM at capacity) are returned
in the response so the UI can surface the reason.
"""
from __future__ import annotations

from typing import Any, Dict, List

from app.agents import rm_pool
from app.db.repositories.clients import get_client
from app.db.repositories.sales_leads import (
    add_event,
    get_sales_lead,
    update_sales_lead,
)


def dispatch_leads(lead_ids: List[int]) -> Dict[str, Any]:
    dispatched: List[Dict[str, Any]] = []
    skipped: List[Dict[str, Any]] = []

    for lead_id in lead_ids:
        lead = get_sales_lead(int(lead_id))
        if not lead:
            skipped.append({"lead_id": lead_id, "reason": "lead_not_found"})
            continue
        if lead["status"] != "unassigned":
            skipped.append({
                "lead_id": lead_id,
                "reason": f"lead_status_is_{lead['status']}",
            })
            continue

        client = get_client(int(lead["client_id"]))
        if not client:
            skipped.append({"lead_id": lead_id, "reason": "client_not_found"})
            continue

        segment = client.get("segment")
        if segment == "Mass":
            update_sales_lead(lead_id, {
                "dispatch_channel": "CCC",
                "status": "assigned",
            })
            add_event(lead_id, "lead_dispatched", {
                "dispatch_channel": "CCC",
                "reason": "Mass segment - routed to Call Centre.",
                "actor": "manager",
            })
            dispatched.append({
                "lead_id": lead_id, "dispatch_channel": "CCC", "rm_id": None,
                "reason": "Mass segment - routed to Call Centre.",
            })
            continue

        if segment in ("BBRM", "BBPM"):
            match = rm_pool.assign_rm_for_client(client)
            if match["rm_id"]:
                update_sales_lead(lead_id, {
                    "dispatch_channel": "RM",
                    "assigned_rm_id": match["rm_id"],
                    "status": "assigned",
                })
                add_event(lead_id, "lead_dispatched", {
                    "dispatch_channel": "RM",
                    "rm_id": match["rm_id"],
                    "reason": match["reason"],
                    "actor": "manager",
                })
                dispatched.append({
                    "lead_id": lead_id, "dispatch_channel": "RM",
                    "rm_id": match["rm_id"], "reason": match["reason"],
                })
            else:
                skipped.append({
                    "lead_id": lead_id,
                    "reason": match["reason"] or "no_rm_available",
                })
            continue

        skipped.append({
            "lead_id": lead_id,
            "reason": f"unsupported_segment_{segment}",
        })

    return {
        "status": "success",
        "dispatched_count": len(dispatched),
        "skipped_count": len(skipped),
        "dispatched": dispatched,
        "skipped": skipped,
    }
