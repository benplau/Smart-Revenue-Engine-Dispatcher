"""Agent 7 - AI Sales Lead Insights Agent.

Generates a short rationale explaining why a given campaign-client pair is a
strong match. Uses an LLM if available, with a deterministic fallback.
"""
from __future__ import annotations

import json
from typing import Any, Dict

from app.agents.base import call_llm


SYSTEM = (
    "You are an AI sales insights assistant for commercial banking RMs. "
    "Explain in 2-3 crisp sentences why a campaign is a good fit for this client. "
    "Reference client industry, size, segment, existing products, and campaign intent. "
    "Avoid marketing fluff. Output plain text only."
)


def _deterministic(client: Dict[str, Any], campaign: Dict[str, Any]) -> str:
    products = campaign.get("products") or []
    product_names = ", ".join(p.get("name", "") for p in products) or "the campaign products"
    existing = []
    try:
        existing = json.loads(client.get("existing_products") or "[]")
    except Exception:
        pass
    angle = (
        f"already holds {', '.join(existing)} - strong cross-sell footing"
        if existing
        else "no overlap with campaign products - clean acquisition angle"
    )
    return (
        f"{client.get('name')} is a {client.get('industry', 'n/a')} firm "
        f"(HKD {(client.get('annual_revenue_hkd') or 0)/1_000_000:.0f}M rev, "
        f"{client.get('segment')} segment, {client.get('credit_rating') or 'unrated'} credit). "
        f"They {angle}. "
        f"Positioning {product_names} aligns with their scale and known engagement profile."
    )


def generate(client: Dict[str, Any], campaign: Dict[str, Any]) -> str:
    llm_prompt = (
        f"Client: {json.dumps({k: client.get(k) for k in ['name','industry','segment','location','annual_revenue_hkd','employee_count','credit_rating','engagement_score','existing_products','relationship_stage']})}\n"
        f"Campaign name: {campaign.get('name')}\n"
        f"Campaign products: {json.dumps([p.get('name') for p in (campaign.get('products') or [])])}\n"
        f"Business case objective: {(campaign.get('business_case') or {}).get('objective')}\n"
    )
    text = call_llm(SYSTEM, llm_prompt, max_tokens=180)
    return text or _deterministic(client, campaign)
