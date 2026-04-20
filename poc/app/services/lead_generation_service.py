"""Lead generation and assignment service.

When a campaign is approved, generate one sales_lead per matched client using
the stored SELECT SQL and criteria. Each lead gets scored, enriched (insight +
background), and assigned per segment/capacity rules.
"""
from __future__ import annotations

import json
from typing import Any, Dict, List

from app.agents import orchestrator
from app.agents import text_to_sql
from app.db.repositories.campaigns import get_campaign
from app.db.repositories.clients import get_client
from app.db.repositories.sales_leads import (
    add_event,
    create_sales_lead,
    list_sales_leads,
)


def generate_for_campaign(campaign_id: int) -> Dict[str, Any]:
    campaign = get_campaign(campaign_id)
    if not campaign:
        raise ValueError("campaign_not_found")
    if campaign["status"] != "approved":
        raise ValueError(f"campaign_not_approved_status_{campaign['status']}")

    existing = list_sales_leads(role="manager", campaign_id=campaign_id)
    if existing:
        return {
            "status": "noop",
            "message": "Leads already generated for this campaign.",
            "existing": len(existing),
        }

    retrieval = text_to_sql.retrieve_clients(campaign.get("selection_criteria", ""))
    matched_rows = retrieval.get("rows", [])

    campaign_for_agents = {
        "id": campaign["id"],
        "name": campaign["name"],
        "products": campaign.get("products") or [],
        "business_case": campaign.get("business_case_json_parsed") or {},
    }

    created_leads: List[Dict[str, Any]] = []
    unassigned_reasons: Dict[str, int] = {}

    for row in matched_rows:
        client = get_client(int(row["id"]))
        if not client:
            continue

        pack = orchestrator.build_sales_lead_pack(client, campaign_for_agents)

        # Resolve dispatch channel at generation time:
        #   - BBRM/BBPM with a matched RM  -> channel='RM', status='assigned'
        #   - Mass clients                 -> channel='CCC', status='assigned' (Call Centre)
        #   - BBRM/BBPM with no RM match   -> unassigned (manager can dispatch later)
        dispatch_channel = None
        status = "unassigned"
        if pack["assigned_rm_id"]:
            dispatch_channel = "RM"
            status = "assigned"
        elif client.get("segment") == "Mass":
            dispatch_channel = "CCC"
            status = "assigned"

        lead_id = create_sales_lead({
            "campaign_id": campaign_id,
            "client_id": client["id"],
            "assigned_rm_id": pack["assigned_rm_id"],
            "dispatch_channel": dispatch_channel,
            "status": status,
            "lead_score": pack["lead_score"],
            "score_rationale": pack["score_rationale"],
            "lead_insight": pack["lead_insight"],
            "client_background": pack["client_background"],
        })
        add_event(lead_id, "lead_generated", {
            "lead_tier": pack["lead_tier"],
            "dispatch_channel": dispatch_channel,
            "assignment_reason": pack["assignment_reason"]
                if dispatch_channel != "CCC"
                else "Mass segment routed to Call Centre (CCC).",
        })
        created_leads.append({
            "lead_id": lead_id, "client_id": client["id"],
            "status": status, "dispatch_channel": dispatch_channel,
        })
        if status == "unassigned":
            reason_key = pack["assignment_reason"][:60]
            unassigned_reasons[reason_key] = unassigned_reasons.get(reason_key, 0) + 1

    return {
        "status": "success",
        "campaign_id": campaign_id,
        "leads_created": len(created_leads),
        "matched_clients": retrieval.get("total", 0),
        "unassigned_summary": unassigned_reasons,
    }
