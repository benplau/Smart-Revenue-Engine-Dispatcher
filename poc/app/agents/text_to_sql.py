"""Agent 2 - Text-to-SQL Client Retrieval.

Parses approved free-text criteria and generates a safe parameterised SQL
SELECT against the `clients` table. Returns matched rows for preview + CSV.

Parser design
-------------
The parser first produces a structured dict describing every recognised
constraint, then emits SQL from the dict. Later occurrences of the same
scalar field (e.g. `segment`) OVERRIDE earlier ones - this is important
because AI refinements conceptually *rewrite* criteria; stacking contradictory
AND-clauses would collapse every campaign to 0 matches.
"""
from __future__ import annotations

import csv
import io
import re
from typing import Any, Dict, List, Tuple

from app.db.repositories.clients import run_select


KNOWN_INDUSTRIES = [
    "Manufacturing", "Logistics", "Retail", "F&B", "Construction",
    "Professional Services", "Technology", "Wholesale Trade", "Healthcare", "Real Estate",
]
KNOWN_SEGMENTS = ["BBRM", "BBPM", "Mass"]
KNOWN_LOCATIONS = ["Hong Kong Island", "Kowloon", "New Territories"]
KNOWN_STAGES = ["prospect", "active", "dormant"]
KNOWN_RATINGS = ["AAA", "AA", "A", "BBB", "BB"]

_QUOTE_STRIP = '"\'`'


def _clean_value(v: str) -> str:
    return v.strip().strip(_QUOTE_STRIP).strip()


def _match_industry(line_low: str) -> str | None:
    # Longer names first so "Wholesale Trade" wins over "Retail".
    for ind in sorted(KNOWN_INDUSTRIES, key=len, reverse=True):
        if ind.lower() in line_low:
            return ind
    return None


def _match_segment(line_low: str) -> str | None:
    # Case-insensitive token match to avoid false positives from substrings.
    tokens = re.findall(r"[a-zA-Z]+", line_low)
    upper_tokens = {t.upper() for t in tokens}
    for seg in KNOWN_SEGMENTS:
        if seg.upper() in upper_tokens:
            return seg
    return None


def _match_location(line_low: str) -> str | None:
    for loc in KNOWN_LOCATIONS:
        if loc.lower() in line_low:
            return loc
    return None


def _match_stage(line_low: str) -> str | None:
    for stage in KNOWN_STAGES:
        # Require at least a word-boundary hit to avoid "active" inside
        # "reactivation" etc.
        if re.search(rf"\b{stage}\b", line_low):
            return stage
    return None


def _match_rating(line: str) -> str | None:
    # Ratings are case-sensitive tokens (AAA, AA, BBB ...).
    tokens = re.findall(r"\b[A-Z]{1,4}\b", line)
    for rating in sorted(KNOWN_RATINGS, key=len, reverse=True):
        if rating in tokens:
            return rating
    return None


def parse_criteria(criteria_text: str) -> Dict[str, Any]:
    """Return a structured dict describing every recognised filter.

    Shape:
        {
          "industry": str | None,
          "segment": str | None,
          "location": str | None,
          "relationship_stage": str | None,
          "credit_rating": str | None,
          "annual_revenue_hkd": (op, value) | None,
          "employee_count": (op, value) | None,
          "engagement_score": (op, value) | None,
          "products_include": set[str],
          "products_exclude": set[str],
        }
    """
    parsed: Dict[str, Any] = {
        "industry": None,
        "segment": None,
        "location": None,
        "relationship_stage": None,
        "credit_rating": None,
        "annual_revenue_hkd": None,
        "employee_count": None,
        "engagement_score": None,
        "products_include": set(),
        "products_exclude": set(),
    }

    for raw_line in (criteria_text or "").splitlines():
        line = raw_line.strip().lstrip("-*\u2022 ").strip()
        if not line:
            continue
        low = line.lower()

        # --- numeric comparisons (these win over string matches) ---
        m = re.search(r"annual[_ ]?revenue(?:_hkd)?\s*(>=|<=|>|<|=)\s*([\d_,.]+)\s*(k|m|mm|hk\$|hkd|million|thousand)?", low)
        if m:
            raw_val = m.group(2).replace("_", "").replace(",", "")
            try:
                value = float(raw_val)
                unit = (m.group(3) or "").strip()
                if unit in ("m", "mm", "million"):
                    value *= 1_000_000
                elif unit in ("k", "thousand"):
                    value *= 1_000
                parsed["annual_revenue_hkd"] = (m.group(1), int(value))
            except ValueError:
                pass

        m = re.search(r"employee(?:_count)?\s*(>=|<=|>|<|=)\s*(\d+)", low)
        if m:
            parsed["employee_count"] = (m.group(1), int(m.group(2)))

        m = re.search(r"engagement[_ ]?score\s*(>=|<=|>|<|=)\s*(\d*\.?\d+)", low)
        if m:
            parsed["engagement_score"] = (m.group(1), float(m.group(2)))

        # --- existing products include / exclude ---
        # Accept: "existing_products contains TRF001" / "does not hold TRF001"
        #         "no active trade finance" is harder - we stick to explicit codes.
        m = re.search(r"existing[_ ]?products?\s*(not\s+contains|does\s*not\s+contain|contains|includes|has)\s+([a-z0-9_,\s]+)", low)
        if m:
            negate = "not" in m.group(1)
            for code in re.findall(r"[A-Za-z][A-Za-z0-9_]+", m.group(2)):
                key = "products_exclude" if negate else "products_include"
                parsed[key].add(code.upper())

        if "without" in low and re.search(r"\b[A-Z]{2,}\d+\b", line):
            for code in re.findall(r"\b[A-Z]{2,}\d+\b", line):
                parsed["products_exclude"].add(code)

        # --- string dimensions ---
        if "industry" in low:
            ind = _match_industry(low)
            if ind:
                parsed["industry"] = ind

        if "segment" in low:
            seg = _match_segment(line)
            if seg:
                parsed["segment"] = seg
        elif not parsed["segment"]:
            # As a fallback for bullets like "- BBPM" with no label
            seg = _match_segment(line)
            # Only accept if the line is effectively just the segment token
            if seg and len(re.findall(r"[a-zA-Z]+", line)) <= 2:
                parsed["segment"] = seg

        if "location" in low or any(loc.lower() in low for loc in KNOWN_LOCATIONS):
            loc = _match_location(low)
            if loc:
                parsed["location"] = loc

        if "relationship" in low or any(s in low for s in KNOWN_STAGES):
            stage = _match_stage(low)
            if stage:
                parsed["relationship_stage"] = stage

        if "credit" in low or "rating" in low:
            rating = _match_rating(line)
            if rating:
                parsed["credit_rating"] = rating

    return parsed


def _parsed_to_where(parsed: Dict[str, Any]) -> Tuple[List[str], List[Any]]:
    where: List[str] = []
    params: List[Any] = []

    def eq(field: str, value: Any) -> None:
        if value is not None:
            where.append(f"{field} = ?")
            params.append(value)

    def cmp(field: str, opval) -> None:
        if opval:
            op, val = opval
            where.append(f"{field} {op} ?")
            params.append(val)

    eq("industry", parsed.get("industry"))
    eq("segment", parsed.get("segment"))
    eq("location", parsed.get("location"))
    eq("relationship_stage", parsed.get("relationship_stage"))
    eq("credit_rating", parsed.get("credit_rating"))
    cmp("annual_revenue_hkd", parsed.get("annual_revenue_hkd"))
    cmp("employee_count", parsed.get("employee_count"))
    cmp("engagement_score", parsed.get("engagement_score"))

    for code in parsed.get("products_include") or []:
        where.append("existing_products LIKE ?")
        params.append(f"%{code}%")
    for code in parsed.get("products_exclude") or []:
        where.append("(existing_products NOT LIKE ? OR existing_products IS NULL)")
        params.append(f"%{code}%")

    return where, params


def build_sql(criteria_text: str) -> Tuple[str, List[Any]]:
    parsed = parse_criteria(criteria_text)
    where, params = _parsed_to_where(parsed)
    base = (
        "SELECT id, name, industry, segment, location, annual_revenue_hkd, employee_count, "
        "credit_rating, relationship_stage, engagement_score, dedicated_rm_id FROM clients"
    )
    if where:
        base += "\nWHERE " + "\n  AND ".join(where)
    base += "\nORDER BY annual_revenue_hkd DESC"
    return base, params


def retrieve_clients(criteria_text: str) -> Dict[str, Any]:
    sql, params = build_sql(criteria_text)
    rows = run_select(sql, tuple(params))
    return {
        "sql": sql,
        "params": params,
        "total": len(rows),
        "rows": rows,
        "parsed": {k: (list(v) if isinstance(v, set) else v)
                   for k, v in parse_criteria(criteria_text).items()},
    }


def to_csv(rows: List[Dict[str, Any]]) -> str:
    if not rows:
        return "id,name,industry,segment,location,annual_revenue_hkd\n"
    buf = io.StringIO()
    fieldnames = list(rows[0].keys())
    writer = csv.DictWriter(buf, fieldnames=fieldnames)
    writer.writeheader()
    for row in rows:
        writer.writerow(row)
    return buf.getvalue()
