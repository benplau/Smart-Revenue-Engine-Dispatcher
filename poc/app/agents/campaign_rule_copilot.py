"""Agent 1 - Campaign Rule Co-Pilot.

Given current natural-language selection criteria, a user intent prompt, and
(optionally) the list of currently-selected campaign products, produce a
fully-rewritten criteria text plus explainable rationale items.

This is a *refinement* agent, not an accumulation agent: the output replaces
the input criteria rather than being concatenated to it. Without this, every
AI refine would pile new (potentially contradictory) rules on top of the old
ones and collapse the client match count to zero.
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional

from app.agents.base import call_llm, normalize_rationale, rationale
from app.agents.text_to_sql import parse_criteria


SYSTEM = (
    "You are a commercial banking Campaign Rule Co-Pilot. You REWRITE natural-"
    "language client selection criteria given: the current criteria, an "
    "optional user refinement prompt, and the list of currently-selected "
    "campaign products. Your output is consumed by a text-to-SQL agent, so "
    "every rule must reference one of these fields: industry, segment "
    "(BBRM/BBPM/Mass), location, annual_revenue_hkd, employee_count, "
    "credit_rating, relationship_stage, engagement_score, existing_products. "
    "Return the FULL refined criteria; do not append to the prior list."
)


PRODUCT_SEGMENT_HINTS = {
    "Trade": ("BBPM", "Manufacturing"),
    "Lending": ("BBPM", None),
    "Markets": ("BBRM", None),
    "Deposit": ("Mass", None),
    "Cash Management": ("BBPM", None),
    "Wealth": ("BBRM", None),
}


def _coerce_criteria_text(raw: Any) -> str:
    """Normalise whatever the LLM returns into a clean bullet-list string.

    The LLM sometimes returns `refined_criteria` as a JSON array of strings
    instead of one multi-line string. Using Python's `str()` on that list
    would produce `"['- a', '- b']"` - which is exactly the bracket/quote
    output users were seeing in the UI. We join with newlines and strip any
    leftover list-literal formatting instead.
    """
    if raw is None:
        return ""
    if isinstance(raw, list):
        lines = [str(item).strip() for item in raw if str(item).strip()]
        # Ensure every non-empty line starts with a single bullet marker.
        normalised = []
        for line in lines:
            line = line.lstrip("-*\u2022 ").strip().strip('"\'')
            if line:
                normalised.append(f"- {line}")
        return "\n".join(normalised)
    text = str(raw).strip()
    # Defensive: if the string looks like a Python/JSON list literal, try to
    # parse it back into a list and re-join.
    if text.startswith("[") and text.endswith("]"):
        for candidate in (text, text.replace("'", '"')):
            try:
                parsed = json.loads(candidate)
            except Exception:
                continue
            if isinstance(parsed, list):
                return _coerce_criteria_text(parsed)
        try:
            import ast
            parsed = ast.literal_eval(text)
            if isinstance(parsed, list):
                return _coerce_criteria_text(parsed)
        except Exception:
            pass
    return text


_INDUSTRY_KEYWORDS = [
    ("manufactur", "Manufacturing"),
    ("logistic", "Logistics"),
    ("wholesale", "Wholesale Trade"),
    ("trade", "Wholesale Trade"),
    ("retail", "Retail"),
    ("f&b", "F&B"),
    ("food", "F&B"),
    ("tech", "Technology"),
    ("health", "Healthcare"),
    ("real estate", "Real Estate"),
    ("construction", "Construction"),
    ("professional", "Professional Services"),
]


def _apply_intent_to_parsed(
    parsed: Dict[str, Any],
    user_intent: str,
    products: List[Dict[str, Any]],
) -> List[Dict[str, str]]:
    """Mutate `parsed` in place using the intent + product hints.

    Returns the rationale items describing each change we made. This is the
    core deterministic refinement: the parsed dict already captures the
    existing criteria; we overwrite / add fields based on the new intent.
    """
    rationale_items: List[Dict[str, str]] = []
    text_lower = (user_intent or "").lower()

    # 1) Product-derived targeting defaults. Applied only when the user has
    #    not explicitly set a segment / industry in their intent, so the user
    #    stays in control.
    if products:
        categories = {p.get("category") for p in products if p.get("category")}
        for cat in categories:
            seg_hint, ind_hint = PRODUCT_SEGMENT_HINTS.get(cat, (None, None))
            if seg_hint and not parsed.get("segment"):
                parsed["segment"] = seg_hint
                rationale_items.append(rationale(
                    "heuristic",
                    f"Defaulted segment to {seg_hint} based on selected '{cat}' product.",
                ))
            if ind_hint and not parsed.get("industry"):
                parsed["industry"] = ind_hint
                rationale_items.append(rationale(
                    "heuristic",
                    f"Defaulted industry to {ind_hint} for '{cat}' product fit.",
                ))
        product_names = ", ".join(p.get("name", "") for p in products)
        if product_names:
            rationale_items.append(rationale(
                "heuristic",
                f"Rules aligned to selected products: {product_names}.",
            ))

    # 2) User intent parsing - explicit overrides always win.
    for kw, industry in _INDUSTRY_KEYWORDS:
        if kw in text_lower:
            parsed["industry"] = industry
            rationale_items.append(rationale(
                "user_intent",
                f"Industry set to {industry} from your prompt.",
            ))
            break

    for seg in ("BBRM", "BBPM", "Mass"):
        if re.search(rf"\b{seg}\b", user_intent or ""):
            parsed["segment"] = seg
            rationale_items.append(rationale(
                "user_intent",
                f"Segment set to {seg} from your prompt.",
            ))
            break

    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(k|m|million|mm)?", text_lower)
    revenue_keywords = ("revenue", "turnover", "size")
    if m and any(k in text_lower for k in revenue_keywords):
        value = float(m.group(1).replace(",", ""))
        unit = (m.group(2) or "").strip()
        if unit in ("m", "mm", "million"):
            value *= 1_000_000
        elif unit == "k":
            value *= 1_000
        op = ">=" if "at least" in text_lower or "above" in text_lower or "min" in text_lower else \
             "<=" if "below" in text_lower or "under" in text_lower or "max" in text_lower else ">="
        parsed["annual_revenue_hkd"] = (op, int(value))
        rationale_items.append(rationale(
            "user_intent",
            f"Annual revenue threshold {op} HKD {int(value):,}.",
        ))

    if "active" in text_lower:
        parsed["relationship_stage"] = "active"
        rationale_items.append(rationale("user_intent", "Restricted to currently active clients."))
    if "dormant" in text_lower:
        parsed["relationship_stage"] = "dormant"
        rationale_items.append(rationale("user_intent", "Restricted to dormant clients for reactivation."))

    if "high engagement" in text_lower or "highly engaged" in text_lower:
        parsed["engagement_score"] = (">=", 0.7)
        rationale_items.append(rationale(
            "heuristic",
            "High-engagement threshold >= 0.7 (top-30% digital engagement).",
        ))

    # "without TRFxxx" / "exclude TRF001"
    for m in re.finditer(r"(?:without|exclude|no)\s+([A-Z]{2,}\d+)", user_intent or ""):
        parsed["products_exclude"].add(m.group(1))
        rationale_items.append(rationale(
            "user_intent",
            f"Exclude clients already holding {m.group(1)}.",
        ))

    # If the user selected Trade products and no explicit include/exclude, push
    # excluding TRF001 holders (focus on new uptake).
    if products and not parsed.get("products_exclude"):
        if any((p.get("category") == "Trade") for p in products):
            parsed["products_exclude"].add("TRF001")
            rationale_items.append(rationale(
                "heuristic",
                "Focus on new Trade uptake: exclude clients already holding TRF001.",
            ))

    return rationale_items


def _emit_criteria_bullets(parsed: Dict[str, Any]) -> str:
    bullets: List[str] = []
    def add(line: str) -> None:
        bullets.append(f"- {line}")

    if parsed.get("industry"):
        add(f"industry: {parsed['industry']}")
    if parsed.get("segment"):
        add(f"segment: {parsed['segment']}")
    if parsed.get("location"):
        add(f"location: {parsed['location']}")
    if parsed.get("relationship_stage"):
        add(f"relationship_stage: {parsed['relationship_stage']}")
    if parsed.get("credit_rating"):
        add(f"credit_rating: {parsed['credit_rating']}")
    if parsed.get("annual_revenue_hkd"):
        op, val = parsed["annual_revenue_hkd"]
        add(f"annual_revenue_hkd {op} {val}")
    if parsed.get("employee_count"):
        op, val = parsed["employee_count"]
        add(f"employee_count {op} {val}")
    if parsed.get("engagement_score"):
        op, val = parsed["engagement_score"]
        add(f"engagement_score {op} {val}")
    for code in sorted(parsed.get("products_include") or []):
        add(f"existing_products contains {code}")
    for code in sorted(parsed.get("products_exclude") or []):
        add(f"existing_products NOT CONTAINS {code}")

    return "\n".join(bullets) if bullets else "- (no criteria yet)"


def _deterministic_refine(
    current: str,
    user_intent: str,
    products: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    parsed = parse_criteria(current or "")
    rationale_items = _apply_intent_to_parsed(parsed, user_intent, products or [])
    if not rationale_items:
        rationale_items.append(rationale(
            "heuristic",
            "No changes suggested - existing criteria already aligned.",
        ))
    refined = _emit_criteria_bullets(parsed)
    return {"refined_criteria": refined, "rationale": rationale_items}


def refine_criteria(
    current_criteria: str,
    user_intent: str,
    products: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Refine selection criteria. Returns {refined_criteria, rationale}.

    The returned rationale REPLACES any prior rationale on the campaign -
    it describes the latest refinement only.
    """
    products = products or []
    product_hint = ""
    if products:
        product_hint = (
            "\nSelected campaign products:\n"
            + "\n".join(f"- {p.get('name')} ({p.get('category')}, {p.get('revenue_pillar')})" for p in products)
        )

    user_prompt = (
        f"Current selection criteria (may be empty):\n{current_criteria or '(none)'}\n\n"
        f"User refinement prompt: {user_intent or '(none - use the product context)'}\n"
        f"{product_hint}\n\n"
        "Return STRICT JSON with this shape:\n"
        "{\n"
        '  "refined_criteria": "bullet list; one rule per line; no duplicates",\n'
        '  "rationale": [{"source": "user_intent"|"heuristic"|"internal", "text": "..."}]\n'
        "}\n"
        "Every rule must reference one of: industry, segment (BBRM/BBPM/Mass), "
        "location, annual_revenue_hkd, employee_count, credit_rating, "
        "relationship_stage, engagement_score, existing_products. The refined "
        "criteria REPLACES (not appends to) the current criteria."
    )
    llm_raw = call_llm(SYSTEM, user_prompt, max_tokens=600)
    if llm_raw:
        try:
            cleaned = llm_raw.strip().strip("`")
            if cleaned.startswith("json"):
                cleaned = cleaned[4:].lstrip()
            parsed = json.loads(cleaned)
            if "refined_criteria" in parsed and "rationale" in parsed:
                parsed["rationale"] = normalize_rationale(parsed.get("rationale"))
                parsed["refined_criteria"] = _coerce_criteria_text(parsed.get("refined_criteria"))
                return parsed
        except Exception:
            pass
    return _deterministic_refine(current_criteria, user_intent, products)


def propose_initial_criteria(
    campaign_idea: str,
    products: Optional[List[Dict[str, Any]]] = None,
    target_segment: Optional[str] = None,
) -> Dict[str, Any]:
    """Seed criteria from an AI campaign proposal idea."""
    # Start with an explicit segment seed so the rewrite agent has something
    # concrete to anchor to, even if no products are passed in yet.
    seed = f"- segment: {target_segment}" if target_segment else ""
    intent = f"Target the ideal client profile for this campaign idea: {campaign_idea}"
    return refine_criteria(seed, intent, products)
