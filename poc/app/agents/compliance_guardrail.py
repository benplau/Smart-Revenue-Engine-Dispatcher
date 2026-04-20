"""Agent 4 - Compliance & Policy Guardrail.

Runs a rule-based policy check over campaign content before submit/approval.
"""
from __future__ import annotations

from typing import Any, Dict, List


POLICY_RATE_MAX_BPS = 60.0
POLICY_PROMOTION_MAX_WEEKS = 12
REQUIRED_FIELDS = [
    "objective",
    "target_segment",
    "expected_response_rate_pct",
    "rate_adjustment_bps",
    "promotion_weeks",
    "risk_controls",
    "success_metrics",
]
FORBIDDEN_PHRASES = [
    "guaranteed profit",
    "risk-free",
    "best return in the market",
    "100% acceptance",
]


def check(campaign: Dict[str, Any]) -> Dict[str, Any]:
    issues: List[Dict[str, str]] = []
    warnings: List[Dict[str, str]] = []

    bc = campaign.get("business_case") or {}

    for field in REQUIRED_FIELDS:
        if not bc.get(field):
            issues.append({
                "severity": "block",
                "code": "missing_required_field",
                "message": f"Business case field '{field}' is required.",
            })

    try:
        bps = float(bc.get("rate_adjustment_bps") or 0)
        if bps > POLICY_RATE_MAX_BPS:
            issues.append({
                "severity": "block",
                "code": "rate_adjustment_over_limit",
                "message": f"Rate adjustment {bps}bps exceeds policy limit of {POLICY_RATE_MAX_BPS}bps.",
            })
    except Exception:
        warnings.append({
            "severity": "warn",
            "code": "rate_adjustment_unparsable",
            "message": "Rate adjustment is not a valid number.",
        })

    try:
        weeks = int(bc.get("promotion_weeks") or 0)
        if weeks > POLICY_PROMOTION_MAX_WEEKS:
            issues.append({
                "severity": "block",
                "code": "promotion_too_long",
                "message": f"Promotion length {weeks} weeks exceeds policy limit of {POLICY_PROMOTION_MAX_WEEKS} weeks.",
            })
    except Exception:
        warnings.append({
            "severity": "warn",
            "code": "promotion_weeks_unparsable",
            "message": "Promotion weeks is not an integer.",
        })

    text_corpus = " ".join([
        str(bc.get(k, "")) for k in bc
    ] + [campaign.get("selection_criteria", "")]).lower()
    for phrase in FORBIDDEN_PHRASES:
        if phrase in text_corpus:
            issues.append({
                "severity": "block",
                "code": "forbidden_marketing_language",
                "message": f"Remove prohibited marketing phrase: '{phrase}'.",
            })

    if not campaign.get("product_ids"):
        issues.append({
            "severity": "block",
            "code": "missing_product",
            "message": "At least one product must be selected.",
        })

    if not campaign.get("selection_criteria", "").strip():
        issues.append({
            "severity": "block",
            "code": "missing_criteria",
            "message": "Client selection criteria cannot be empty.",
        })

    passed = len(issues) == 0
    return {
        "passed": passed,
        "issues": issues,
        "warnings": warnings,
        "summary": (
            "All checks passed."
            if passed
            else f"{len(issues)} blocking issue(s) found."
        ),
    }
