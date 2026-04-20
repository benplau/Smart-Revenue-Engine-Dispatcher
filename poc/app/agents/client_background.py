"""Agent 8 - Client Background Agent.

Generates campaign-relevant client background highlights an RM can lean on.
"""
from __future__ import annotations

import json
from typing import Any, Dict, List

from app.agents.base import call_llm


SYSTEM = (
    "You produce concise, factual client background bullets for a commercial "
    "banking RM. Focus only on items relevant to the specific campaign. "
    "Return 4-6 short bullet points, each one sentence."
)


def _deterministic(client: Dict[str, Any], campaign: Dict[str, Any]) -> str:
    existing: List[str] = []
    try:
        existing = json.loads(client.get("existing_products") or "[]")
    except Exception:
        pass
    revenue_m = (client.get("annual_revenue_hkd") or 0) / 1_000_000
    bullets = [
        f"{client.get('industry')} company based in {client.get('location')}; "
        f"revenue HKD {revenue_m:.0f}M with {client.get('employee_count')} employees.",
        f"Segment: {client.get('segment')}, credit rating {client.get('credit_rating') or 'unrated'}, "
        f"relationship stage '{client.get('relationship_stage')}'.",
        f"Digital engagement score {client.get('engagement_score')}, "
        f"{'high responsiveness to digital outreach' if (client.get('engagement_score') or 0) >= 0.7 else 'moderate digital responsiveness'}.",
        "Existing product footprint: " + (", ".join(existing) if existing else "no active products on file."),
    ]
    products = campaign.get("products") or []
    if products:
        bullets.append(
            "Campaign context: targeting "
            + ", ".join(p.get("name", "") for p in products)
            + " aligned to the client scale and industry."
        )
    return "\n".join(f"- {b}" for b in bullets)


def generate(client: Dict[str, Any], campaign: Dict[str, Any]) -> str:
    llm_prompt = (
        f"Client record: {json.dumps({k: client.get(k) for k in ['name','industry','segment','location','annual_revenue_hkd','employee_count','credit_rating','engagement_score','existing_products','relationship_stage','description']})}\n"
        f"Campaign: {campaign.get('name')} - products: "
        f"{json.dumps([p.get('name') for p in (campaign.get('products') or [])])}\n"
        f"Business case objective: {(campaign.get('business_case') or {}).get('objective')}"
    )
    text = call_llm(SYSTEM, llm_prompt, max_tokens=260)
    return text or _deterministic(client, campaign)
