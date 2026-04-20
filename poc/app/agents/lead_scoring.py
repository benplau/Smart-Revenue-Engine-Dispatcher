"""Agent 5 - Sales Lead Scoring Agent.

Scores a campaign-client pair on acceptance likelihood using client history and
campaign targeting fit. Deterministic scoring is paired with a generated
short rationale.
"""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Dict


def _safe_datetime(value) -> datetime:
    if not value:
        return datetime.utcnow()
    try:
        return datetime.fromisoformat(str(value).replace("Z", ""))
    except Exception:
        return datetime.utcnow()


def score(client: Dict[str, Any], campaign: Dict[str, Any]) -> Dict[str, Any]:
    engagement = float(client.get("engagement_score") or 0.5)
    rating = (client.get("credit_rating") or "").upper()
    rating_score = {"AAA": 1.0, "AA": 0.9, "A": 0.8, "BBB": 0.65, "BB": 0.45}.get(rating, 0.55)
    segment_score = {"BBRM": 0.9, "BBPM": 0.75, "Mass": 0.6}.get(client.get("segment", ""), 0.6)

    last_deal = _safe_datetime(client.get("last_deal_at"))
    days_since_deal = max(1, (datetime.utcnow() - last_deal).days)
    recency_score = max(0.2, 1.0 - min(days_since_deal, 720) / 720)

    existing_products = []
    try:
        existing_products = json.loads(client.get("existing_products") or "[]")
    except Exception:
        pass

    campaign_products = campaign.get("products") or []
    campaign_codes = {p.get("product_code") for p in campaign_products if p.get("product_code")}
    overlap = campaign_codes.intersection(existing_products)
    cross_sell_score = 0.85 if campaign_codes and not overlap else (0.55 if overlap else 0.6)

    raw = (
        0.30 * engagement
        + 0.20 * rating_score
        + 0.15 * segment_score
        + 0.15 * recency_score
        + 0.20 * cross_sell_score
    )
    final = round(max(0.0, min(1.0, raw)), 3)

    rationale = (
        f"Engagement {engagement:.2f} (w30%) | Rating {rating or 'n/a'} ({rating_score:.2f}, w20%) | "
        f"Segment {client.get('segment')} ({segment_score:.2f}, w15%) | "
        f"Recency {days_since_deal}d ({recency_score:.2f}, w15%) | "
        f"Cross-sell {'new' if not overlap else 'overlap'} ({cross_sell_score:.2f}, w20%)"
    )

    tier = "high" if final >= 0.75 else "medium" if final >= 0.55 else "low"
    return {"score": final, "tier": tier, "rationale": rationale}
