"""Agent 3 - Business Case & Recommendation Agent.

Combines internal past records (Agent 3.1) and external market trends (Agent 3.2)
to draft or refine the structured business case.

Business case schema (10 fields):
  1. objective
  2. target_segment
  3. expected_response_rate_pct
  4. rate_adjustment_bps
  5. promotion_weeks
  6. milestone_incentives
  7. expected_revenue_hkd
  8. expected_lead_count
  9. risk_controls
 10. success_metrics
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional

from app.agents import market_trends, past_records
from app.agents.base import call_llm, normalize_rationale, rationale


BUSINESS_CASE_FIELDS = [
    "objective",
    "target_segment",
    "expected_response_rate_pct",
    "rate_adjustment_bps",
    "promotion_weeks",
    "milestone_incentives",
    "expected_revenue_hkd",
    "expected_lead_count",
    "risk_controls",
    "success_metrics",
]


def empty_case() -> Dict[str, Any]:
    return {f: "" for f in BUSINESS_CASE_FIELDS}


def _parse_intent_adjustments(user_intent: str) -> Dict[str, Any]:
    """Pull explicit numerical overrides out of a free-text prompt."""
    low = (user_intent or "").lower()
    adj: Dict[str, Any] = {}
    if any(kw in low for kw in ("aggressive", "push harder", "stronger")):
        adj["bps_bias"] = 10
        adj["weeks_bias"] = 2
    elif any(kw in low for kw in ("conservative", "soften", "lower risk")):
        adj["bps_bias"] = -10
        adj["weeks_bias"] = -2
    m = re.search(r"(\d+)\s*bps", low)
    if m:
        adj["rate_adjustment_bps"] = int(m.group(1))
    m = re.search(r"(\d+)\s*weeks?", low)
    if m:
        adj["promotion_weeks"] = int(m.group(1))
    return adj


def _deterministic_recommend(
    current: Dict[str, Any],
    user_intent: str,
    product_category: Optional[str],
    target_segment: Optional[str],
    expected_lead_count: Optional[int],
    products: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    past = past_records.analyze(product_category=product_category, segment=target_segment)
    trends = market_trends.analyze(product_category=product_category)
    anchors = past.get("anchors", {})
    intent_adj = _parse_intent_adjustments(user_intent)
    products = products or []

    # IMPORTANT: This is a rewrite, not a merge. We start from a fresh case
    # and only preserve the prior user_intent/custom text that the rewrite
    # explicitly reuses - so every refine produces a coherent business case
    # aligned to the current products, segment and evidence.
    recommended = empty_case()
    rationale_items: List[Dict[str, str]] = []

    product_names = ", ".join(p.get("name", "") for p in products)

    recommended["objective"] = (
        f"Drive incremental {product_category or 'product'} adoption "
        f"in {target_segment or 'the selected'} segment via a short-cycle "
        f"promotion{(' on ' + product_names) if product_names else ''}."
    )
    rationale_items.append(rationale(
        "internal",
        f"Objective rewritten to match current scope ({product_category or 'n/a'} / "
        f"{target_segment or 'n/a'}).",
    ))

    if target_segment:
        recommended["target_segment"] = target_segment
        rationale_items.append(rationale(
            "internal", f"Target segment set to {target_segment}.",
        ))

    # Response rate: anchor on history unless the user supplied a number.
    response_rate = anchors.get("avg_response_rate_pct") or 20.0
    recommended["expected_response_rate_pct"] = response_rate
    rationale_items.append(rationale(
        "internal",
        f"Expected response rate {response_rate}% (avg of past {product_category or 'category'} campaigns"
        + (f", best: {anchors.get('best_campaign')}" if anchors.get("best_campaign") else "")
        + ").",
    ))

    # Rate adjustment: anchor from history, flex with external trend & user bias.
    base_bps = intent_adj.get("rate_adjustment_bps") \
        if "rate_adjustment_bps" in intent_adj \
        else (anchors.get("suggested_rate_adjustment_bps") or 15.0)
    net_dir = trends.get("net_direction")
    if "rate_adjustment_bps" not in intent_adj:
        if net_dir == "down":
            base_bps = max(0, base_bps - 5)
            rationale_items.append(rationale(
                "external",
                "Benchmark rates easing - reduced concession by 5bps.",
            ))
        elif net_dir == "up":
            base_bps = base_bps + 5
            rationale_items.append(rationale(
                "external",
                "Benchmark rates trending up - increased concession by 5bps for competitiveness.",
            ))
        else:
            rationale_items.append(rationale(
                "external",
                "Neutral external rate signal - kept concession at historical average.",
            ))
    base_bps += intent_adj.get("bps_bias", 0)
    recommended["rate_adjustment_bps"] = max(0, round(base_bps, 1))

    # Promotion weeks
    weeks = intent_adj.get("promotion_weeks") or anchors.get("suggested_promotion_weeks") or 6
    weeks += intent_adj.get("weeks_bias", 0)
    weeks = max(2, min(12, int(weeks)))
    recommended["promotion_weeks"] = weeks
    rationale_items.append(rationale(
        "internal",
        f"Promotion length {weeks} weeks (history + user intent).",
    ))

    recommended["milestone_incentives"] = (
        "Tier 1: +5bps on signing within week 2; "
        "Tier 2: +10bps if facility utilised within week 4; "
        "Tier 3: fee waiver on first cross-product add-on within 60 days."
    )
    rationale_items.append(rationale(
        "internal",
        "Progressive milestone incentives to accelerate conversion and cross-sell.",
    ))

    # Revenue / lead projection
    leads = int(expected_lead_count or 200)
    win_leads = int(round(leads * (recommended["expected_response_rate_pct"] or 0) / 100.0))
    avg_ticket = 250_000 if product_category in ("Lending", "Trade") else 120_000
    recommended["expected_lead_count"] = leads
    recommended["expected_revenue_hkd"] = int(win_leads * avg_ticket)
    rationale_items.append(rationale(
        "internal",
        f"Revenue = {leads} leads x {recommended['expected_response_rate_pct']}% win x HKD {avg_ticket:,} avg ticket.",
    ))

    recommended["risk_controls"] = (
        "Credit rating floor BBB; segment-specific RM approval on exposure > HKD 20M; "
        "monthly portfolio quality review."
    )
    rationale_items.append(rationale(
        "internal",
        "Standard risk controls retained from prior approved campaigns.",
    ))
    recommended["success_metrics"] = (
        "Lead acceptance >= 80%, response rate >= anchor, funded revenue within 10% of plan, "
        "NPS of acquired clients >= 30."
    )
    rationale_items.append(rationale(
        "internal",
        "KPIs mirror the bank's campaign-effectiveness scorecard.",
    ))

    if user_intent and user_intent.strip():
        rationale_items.append(rationale(
            "user_intent",
            f"User refinement applied: {user_intent.strip()}",
        ))

    return {
        "business_case": recommended,
        "rationale": rationale_items,
        "internal_evidence": past.get("evidence", []),
        "external_evidence": trends.get("evidence", []),
    }


def recommend(
    current_case: Optional[Dict[str, Any]],
    user_intent: str = "",
    product_category: Optional[str] = None,
    target_segment: Optional[str] = None,
    expected_lead_count: Optional[int] = None,
    products: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Produce a rewritten business case + rationale (internal vs external).

    NOTE: This is a full rewrite, not a merge. The returned rationale
    replaces any prior rationale on the campaign - callers should overwrite,
    not concatenate.
    """
    deterministic = _deterministic_recommend(
        current_case or empty_case(),
        user_intent,
        product_category,
        target_segment,
        expected_lead_count,
        products,
    )

    system = (
        "You are a commercial banking Business Case Agent. Combine internal historical "
        "campaign evidence and official external market trends to refine a structured "
        "business case. Every recommendation must be traceable to either 'internal' or "
        "'external' evidence."
    )
    user_prompt = (
        f"Current case JSON: {json.dumps(current_case or {})}\n"
        f"User intent: {user_intent}\n"
        f"Product category: {product_category}\n"
        f"Target segment: {target_segment}\n"
        f"Expected lead count: {expected_lead_count}\n"
        f"Internal evidence: {json.dumps(deterministic['internal_evidence'])}\n"
        f"External evidence: {json.dumps(deterministic['external_evidence'])}\n"
        f"Deterministic baseline business case: {json.dumps(deterministic['business_case'])}\n\n"
        f"Return STRICT JSON with keys: business_case (object with fields {BUSINESS_CASE_FIELDS}), "
        "rationale (list of {source: 'internal'|'external'|'user_intent', text: ...})."
    )
    llm_raw = call_llm(system, user_prompt, max_tokens=900)
    if llm_raw:
        try:
            cleaned = llm_raw.strip().strip("`")
            if cleaned.startswith("json"):
                cleaned = cleaned[4:].lstrip()
            parsed = json.loads(cleaned)
            if "business_case" in parsed and "rationale" in parsed:
                bc = parsed.get("business_case") or {}
                if not isinstance(bc, dict):
                    bc = {}
                # Ensure every expected field exists and is a scalar/string.
                clean_bc = {}
                for field in BUSINESS_CASE_FIELDS:
                    val = bc.get(field, deterministic["business_case"].get(field, ""))
                    if isinstance(val, (dict, list)):
                        val = json.dumps(val, ensure_ascii=False)
                    clean_bc[field] = val
                parsed["business_case"] = clean_bc
                parsed["rationale"] = normalize_rationale(parsed.get("rationale"))
                parsed["internal_evidence"] = deterministic["internal_evidence"]
                parsed["external_evidence"] = deterministic["external_evidence"]
                return parsed
        except Exception:
            pass
    return deterministic
