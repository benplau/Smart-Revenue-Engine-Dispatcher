"""Agent 6 - RM Pool Agent.

Dispatches sales leads according to segment rules:
  - BBRM clients: must go to their dedicated RM.
  - BBPM clients: any RM with segment_pool == 'BBPM'.
  - Mass clients: not assigned (remain unassigned).

Hard cap: each RM can hold at most 10 leads in Assigned or In Progress status.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from app.db.repositories.rms import get_rm, get_active_load, list_rms


MAX_ACTIVE_LOAD = 10


def assign_rm_for_client(client: Dict[str, Any]) -> Dict[str, Any]:
    segment = client.get("segment")

    if segment == "Mass":
        return {"rm_id": None, "reason": "Mass segment does not receive RM assignment."}

    if segment == "BBRM":
        dedicated_rm_id = client.get("dedicated_rm_id")
        if not dedicated_rm_id:
            return {"rm_id": None, "reason": "BBRM client has no dedicated RM recorded - kept unassigned."}
        rm = get_rm(int(dedicated_rm_id))
        if not rm:
            return {"rm_id": None, "reason": "Dedicated RM record not found."}
        load = get_active_load(int(dedicated_rm_id))
        if load >= MAX_ACTIVE_LOAD:
            return {
                "rm_id": None,
                "reason": f"Dedicated RM '{rm['name']}' at capacity ({load}/{MAX_ACTIVE_LOAD}); lead queued unassigned.",
            }
        return {
            "rm_id": int(dedicated_rm_id),
            "reason": f"Dedicated RM '{rm['name']}' for BBRM client (load {load+1}/{MAX_ACTIVE_LOAD}).",
        }

    if segment == "BBPM":
        bbpm_rms = list_rms(segment_pool="BBPM")
        ranked: List[Dict[str, Any]] = []
        for rm in bbpm_rms:
            load = get_active_load(rm["id"])
            if load >= MAX_ACTIVE_LOAD:
                continue
            industries = [i.strip() for i in (rm.get("industries_focus") or "").split(",") if i.strip()]
            industry_fit = 1 if client.get("industry") in industries else 0
            location_fit = 1 if rm.get("location") == client.get("location") else 0
            ranked.append({
                "rm": rm,
                "load": load,
                "score": (industry_fit * 2) + location_fit - (load * 0.1),
            })
        if not ranked:
            return {"rm_id": None, "reason": "All BBPM RMs at capacity - lead kept unassigned."}
        ranked.sort(key=lambda x: x["score"], reverse=True)
        chosen = ranked[0]
        return {
            "rm_id": int(chosen["rm"]["id"]),
            "reason": (
                f"BBPM pool pick: '{chosen['rm']['name']}' "
                f"(load {chosen['load']+1}/{MAX_ACTIVE_LOAD}, "
                f"industry_match={client.get('industry') in (chosen['rm'].get('industries_focus') or '')}, "
                f"location_match={chosen['rm'].get('location') == client.get('location')})"
            ),
        }

    return {"rm_id": None, "reason": f"Unknown segment '{segment}' - left unassigned."}
