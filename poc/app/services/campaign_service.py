"""Campaign lifecycle service.

Covers create / save / submit / approve / reject / abandon transitions.
All status transitions are centralised here to keep invariants consistent.
"""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Dict, List, Optional

from app.agents import orchestrator
from app.agents.base import normalize_rationale
from app.db.repositories.campaigns import (
    add_approval,
    create_campaign,
    get_campaign,
    update_campaign,
)
from app.db.repositories.products import get_products_by_ids


VALID_STATUSES = {"in_progress", "pending_approval", "approved", "rejected", "abandoned"}


def create(payload: Dict[str, Any]) -> int:
    product_ids = payload.get("product_ids") or []
    record = {
        "name": payload.get("name", "Untitled Campaign"),
        "created_by_user": payload.get("created_by_user", "product_user"),
        "entry_mode": payload.get("entry_mode", "blank"),
        "selection_criteria": payload.get("selection_criteria", ""),
        "criteria_rationale": json.dumps(normalize_rationale(payload.get("criteria_rationale"))),
        "generated_sql": payload.get("generated_sql", ""),
        "matched_client_count": int(payload.get("matched_client_count") or 0),
        "business_case_json": json.dumps(payload.get("business_case") or {}),
        "business_case_rationale": json.dumps(normalize_rationale(payload.get("business_case_rationale"))),
        "status": "in_progress",
        "product_ids": product_ids,
    }
    return create_campaign(record)


NAME_ONLY_KEYS = {"name"}


def save(campaign_id: int, payload: Dict[str, Any]) -> None:
    campaign = get_campaign(campaign_id)
    if not campaign:
        raise ValueError("campaign_not_found")

    # Allow name-only edits on any non-abandoned campaign (so managers can
    # rename an approved / pending campaign). Other edits still require the
    # campaign to be in an editable status.
    non_name_keys = set(payload.keys()) - NAME_ONLY_KEYS
    if non_name_keys and campaign["status"] not in ("in_progress", "rejected"):
        raise ValueError(f"campaign_not_editable_in_status_{campaign['status']}")

    data: Dict[str, Any] = {}
    if "name" in payload:
        data["name"] = payload["name"]
    if "selection_criteria" in payload:
        data["selection_criteria"] = payload["selection_criteria"]
    if "criteria_rationale" in payload:
        data["criteria_rationale"] = json.dumps(normalize_rationale(payload["criteria_rationale"]))
    if "generated_sql" in payload:
        data["generated_sql"] = payload["generated_sql"]
    if "matched_client_count" in payload:
        data["matched_client_count"] = int(payload["matched_client_count"] or 0)
    if "business_case" in payload:
        data["business_case_json"] = json.dumps(payload["business_case"] or {})
    if "business_case_rationale" in payload:
        data["business_case_rationale"] = json.dumps(normalize_rationale(payload["business_case_rationale"]))
    if "product_ids" in payload:
        data["product_ids"] = payload["product_ids"]
    if data:
        # A rejected campaign that is being edited should reopen to in_progress.
        if campaign["status"] == "rejected" and non_name_keys:
            data["status"] = "in_progress"
        update_campaign(campaign_id, data)


def submit(campaign_id: int, actor: str = "product_user") -> Dict[str, Any]:
    campaign = get_campaign(campaign_id)
    if not campaign:
        raise ValueError("campaign_not_found")
    if campaign["status"] not in ("in_progress", "rejected"):
        raise ValueError(f"cannot_submit_from_status_{campaign['status']}")

    check_payload = {
        "selection_criteria": campaign.get("selection_criteria"),
        "business_case": campaign.get("business_case_json_parsed") or {},
        "product_ids": [p["id"] for p in campaign.get("products") or []],
    }
    result = orchestrator.compliance_check(check_payload)
    if not result["passed"]:
        return {"status": "blocked", "compliance": result}

    update_campaign(campaign_id, {"status": "pending_approval"})
    add_approval(campaign_id, "submit", actor, comment=None)
    return {"status": "pending_approval", "compliance": result}


def approve(campaign_id: int, actor: str, comment: Optional[str]) -> Dict[str, Any]:
    campaign = get_campaign(campaign_id)
    if not campaign:
        raise ValueError("campaign_not_found")
    if campaign["status"] != "pending_approval":
        raise ValueError(f"cannot_approve_from_status_{campaign['status']}")

    update_campaign(campaign_id, {
        "status": "approved",
        "approval_comment": comment or "",
        "approved_by": actor,
        "approved_at": datetime.utcnow().isoformat(),
    })
    add_approval(campaign_id, "approve", actor, comment)
    return {"status": "approved"}


def reject(campaign_id: int, actor: str, comment: Optional[str]) -> Dict[str, Any]:
    campaign = get_campaign(campaign_id)
    if not campaign:
        raise ValueError("campaign_not_found")
    if campaign["status"] != "pending_approval":
        raise ValueError(f"cannot_reject_from_status_{campaign['status']}")

    update_campaign(campaign_id, {
        "status": "rejected",
        "approval_comment": comment or "",
        "approved_by": actor,
        "approved_at": datetime.utcnow().isoformat(),
    })
    add_approval(campaign_id, "reject", actor, comment)
    return {"status": "rejected"}


def abandon(campaign_id: int, actor: str) -> Dict[str, Any]:
    campaign = get_campaign(campaign_id)
    if not campaign:
        raise ValueError("campaign_not_found")
    if campaign["status"] in ("approved", "pending_approval"):
        raise ValueError(f"cannot_abandon_from_status_{campaign['status']}")

    update_campaign(campaign_id, {"status": "abandoned"})
    add_approval(campaign_id, "abandon", actor, None)
    return {"status": "abandoned"}


def primary_product_category(campaign: Dict[str, Any]) -> Optional[str]:
    products = campaign.get("products") or []
    if products:
        return products[0].get("category")
    return None


def primary_target_segment(campaign: Dict[str, Any]) -> Optional[str]:
    bc = campaign.get("business_case_json_parsed") or {}
    return bc.get("target_segment")
