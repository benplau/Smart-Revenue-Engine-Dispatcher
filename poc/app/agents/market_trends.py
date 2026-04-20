"""Agent 3.2 - External Market Trends Agent.

Uses one official external source (HKMA by default, seeded into the DB) to
surface trend signals relevant to the campaign topic.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from app.db.repositories.campaigns import get_market_trends


TOPIC_HINTS = {
    "Trade": ["SME Lending", "FX"],
    "Markets": ["FX Volatility", "HKD"],
    "Lending": ["SME Lending", "HKD Liquidity"],
    "Deposit": ["Deposit Rates", "HKD Liquidity"],
    "Cash Management": ["HKD Liquidity"],
    "Wealth": ["Deposit Rates"],
}


def analyze(product_category: Optional[str] = None) -> Dict[str, Any]:
    trends = get_market_trends()
    if product_category and product_category in TOPIC_HINTS:
        hints = [h.lower() for h in TOPIC_HINTS[product_category]]
        prioritised = [t for t in trends if any(h in t["topic"].lower() or h in t["headline"].lower() for h in hints)]
        if prioritised:
            trends = prioritised

    if not trends:
        return {"evidence": [], "summary": "No recent official market signals found."}

    evidence = [
        {
            "source": t["source"],
            "topic": t["topic"],
            "headline": t["headline"],
            "signal_direction": t["signal_direction"],
            "magnitude_pct": t["magnitude_pct"],
            "summary": t["summary"],
        }
        for t in trends[:4]
    ]

    directions = [t["signal_direction"] for t in trends]
    net_direction = max(set(directions), key=directions.count)
    summary = (
        f"{len(trends)} recent {trends[0]['source']} signals; net direction '{net_direction}'. "
        f"Top signal: {trends[0]['headline']}."
    )
    return {"evidence": evidence, "summary": summary, "net_direction": net_direction}
