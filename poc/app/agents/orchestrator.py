"""Agent 10 - Orchestrator Agent.

Coordinates the other agents across the workflow stages. This module does not
hold state; it simply wires agent calls together so services and routes stay
thin and so the stage sequencing is explicit in one place.
"""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from app.agents import (
    business_case,
    campaign_rule_copilot,
    client_background,
    compliance_guardrail,
    lead_insights,
    lead_scoring,
    market_trends,
    past_records,
    rm_pool,
    text_to_sql,
)


def propose_ai_campaign(product_category: str, target_segment: str) -> Dict[str, Any]:
    """AI Proposal entry mode: generate a full initial draft."""
    from app.db.repositories.products import list_products

    idea = (
        f"Grow {product_category} uptake in {target_segment} segment via a "
        f"short, targeted promotion with milestone incentives."
    )
    # Pick the default product(s) for this category so the criteria agent can
    # tailor client rules to the real product attributes.
    default_products = [p for p in list_products() if p.get("category") == product_category][:2]
    criteria = campaign_rule_copilot.propose_initial_criteria(
        idea, products=default_products, target_segment=target_segment,
    )
    bc = business_case.recommend(
        current_case=None,
        user_intent=f"Draft initial case for {product_category} campaign in {target_segment}",
        product_category=product_category,
        target_segment=target_segment,
        expected_lead_count=200,
    )
    return {
        "campaign_idea": idea,
        "selection_criteria": criteria["refined_criteria"],
        "criteria_rationale": criteria["rationale"],
        "business_case": bc["business_case"],
        "business_case_rationale": bc["rationale"],
        "internal_evidence": bc.get("internal_evidence", []),
        "external_evidence": bc.get("external_evidence", []),
    }


def refine_criteria(
    current_criteria: str,
    user_intent: str,
    products: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    return campaign_rule_copilot.refine_criteria(current_criteria, user_intent, products)


def retrieve_clients(criteria: str) -> Dict[str, Any]:
    return text_to_sql.retrieve_clients(criteria)


def refine_business_case(
    current_case: Dict[str, Any],
    user_intent: str,
    product_category: Optional[str],
    target_segment: Optional[str],
    expected_lead_count: Optional[int],
    products: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    return business_case.recommend(
        current_case=current_case,
        user_intent=user_intent,
        product_category=product_category,
        target_segment=target_segment,
        expected_lead_count=expected_lead_count,
        products=products,
    )


def compliance_check(campaign_payload: Dict[str, Any]) -> Dict[str, Any]:
    return compliance_guardrail.check(campaign_payload)


def build_sales_lead_pack(client: Dict[str, Any], campaign: Dict[str, Any]) -> Dict[str, Any]:
    """Stage 2+3 per-lead generation: scoring, insight, background, RM assignment."""
    score = lead_scoring.score(client, campaign)
    insight = lead_insights.generate(client, campaign)
    background = client_background.generate(client, campaign)
    assignment = rm_pool.assign_rm_for_client(client)
    return {
        "lead_score": score["score"],
        "lead_tier": score["tier"],
        "score_rationale": score["rationale"],
        "lead_insight": insight,
        "client_background": background,
        "assigned_rm_id": assignment["rm_id"],
        "assignment_reason": assignment["reason"],
    }


def summarise_trends(product_category: Optional[str]) -> Dict[str, Any]:
    return market_trends.analyze(product_category=product_category)


def summarise_past(product_category: Optional[str], segment: Optional[str]) -> Dict[str, Any]:
    return past_records.analyze(product_category=product_category, segment=segment)
