"""Agent 3.1 - Past Records Analysis Agent.

Summarises internal past campaign outcomes relevant to a given product
category / segment, and derives numerical anchors for recommendations.
"""
from __future__ import annotations

from statistics import mean
from typing import Any, Dict, List, Optional

from app.db.repositories.campaigns import get_past_campaign_outcomes


def analyze(product_category: Optional[str] = None, segment: Optional[str] = None) -> Dict[str, Any]:
    rows = get_past_campaign_outcomes(product_category=product_category)
    if segment:
        rows = [r for r in rows if r["target_segment"] == segment] or rows

    if not rows:
        return {
            "evidence": [],
            "anchors": {},
            "summary": "No historical campaigns found for this profile.",
        }

    response_rates = [r["response_rate_pct"] for r in rows]
    rate_adjs = [r["avg_rate_adjustment_bps"] for r in rows]
    promos = [r["promotion_weeks"] for r in rows]

    anchors = {
        "avg_response_rate_pct": round(mean(response_rates), 1),
        "suggested_rate_adjustment_bps": round(mean(rate_adjs), 1),
        "suggested_promotion_weeks": round(mean(promos)),
        "best_campaign": max(rows, key=lambda r: r["response_rate_pct"])["campaign_name"],
    }

    evidence = [
        {
            "campaign_name": r["campaign_name"],
            "quarter": r["quarter"],
            "target_segment": r["target_segment"],
            "response_rate_pct": r["response_rate_pct"],
            "avg_rate_adjustment_bps": r["avg_rate_adjustment_bps"],
            "promotion_weeks": r["promotion_weeks"],
            "summary": r["summary"],
        }
        for r in rows[:5]
    ]

    summary = (
        f"Across {len(rows)} past campaigns for "
        f"{product_category or 'this category'}"
        f"{' in ' + segment if segment else ''}, "
        f"average response rate is {anchors['avg_response_rate_pct']}% with "
        f"{anchors['suggested_rate_adjustment_bps']}bps typical rate concession "
        f"over {anchors['suggested_promotion_weeks']}-week windows."
    )

    return {"evidence": evidence, "anchors": anchors, "summary": summary}
