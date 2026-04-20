"""Seed poc3 with realistic synthetic data.

Creates clients across BBRM / BBPM / Mass segments, products, RMs, past campaign
outcomes, and market trend signals. Safe to re-run: drops existing data first.
"""
from __future__ import annotations

import json
import random
import sys
from datetime import datetime, timedelta
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


from app.db.database import get_db_connection, init_db  # noqa: E402


random.seed(42)


INDUSTRIES = [
    "Manufacturing",
    "Logistics",
    "Retail",
    "F&B",
    "Construction",
    "Professional Services",
    "Technology",
    "Wholesale Trade",
    "Healthcare",
    "Real Estate",
]

LOCATIONS = [
    "Hong Kong Island",
    "Kowloon",
    "New Territories",
]

CREDIT_RATINGS = ["AAA", "AA", "A", "BBB", "BB"]

SEG_WEIGHTS = [("BBRM", 0.15), ("BBPM", 0.35), ("Mass", 0.50)]


def weighted_segment() -> str:
    r = random.random()
    acc = 0.0
    for seg, w in SEG_WEIGHTS:
        acc += w
        if r <= acc:
            return seg
    return "Mass"


PRODUCTS = [
    ("TRF001", "Trade Finance Line", "Trade", "NII",
     "Working-capital trade finance facility for import/export businesses.",
     "BBRM,BBPM"),
    ("LOAN001", "Business Term Loan", "Lending", "NII",
     "Mid-term business expansion loan with fixed repayments.",
     "BBRM,BBPM,Mass"),
    ("FX001", "FX Hedging Package", "Markets", "Non-II",
     "FX forwards and structured hedging for cross-border receivables.",
     "BBRM,BBPM"),
    ("DEP001", "Corporate Deposit+", "Deposit", "NII",
     "Tiered corporate deposit account with enhanced yield.",
     "BBRM,BBPM,Mass"),
    ("CASH001", "Cash Management Suite", "Cash Management", "Non-II",
     "Collections, payables, and sweeping for SME operations.",
     "BBRM,BBPM,Mass"),
    ("WEALTH001", "Business Wealth Plan", "Wealth", "Non-II",
     "Treasury wealth allocation for surplus corporate cash.",
     "BBRM,BBPM"),
]


RM_NAMES = [
    ("Alex Chan", "BBRM", "Hong Kong Island"),
    ("Bianca Leung", "BBRM", "Kowloon"),
    ("Calvin Wong", "BBRM", "Hong Kong Island"),
    ("Daphne Ho", "BBRM", "New Territories"),
    ("Ethan Lam", "BBPM", "Hong Kong Island"),
    ("Fiona Yip", "BBPM", "Kowloon"),
    ("Gary Cheng", "BBPM", "New Territories"),
    ("Hazel Lo", "BBPM", "Kowloon"),
    ("Ivan Tsui", "BBPM", "Hong Kong Island"),
    ("Jasmine Poon", "BBPM", "New Territories"),
]


PAST_OUTCOMES = [
    ("Q1 Trade Boost", "Trade", "BBRM", "2025Q1", 180, 48, 26.7, 15.0, 6,
     "Tight targeting on active importers drove strong uptake at moderate 15bps concession."),
    ("Q1 FX Hedge Uplift", "Markets", "BBPM", "2025Q1", 220, 41, 18.6, 8.0, 4,
     "Volatile HKD/USD period; FX forwards outperformed structured products on acceptance."),
    ("Q2 Cash Sweep", "Cash Management", "BBPM", "2025Q2", 310, 72, 23.2, 0.0, 8,
     "Zero-rate concession, value driven by sweeping and tiered reporting."),
    ("Q2 Term Loan Growth", "Lending", "BBRM", "2025Q2", 140, 31, 22.1, 25.0, 10,
     "Longer 10-week promotion with 25bps discount beat prior shorter cycles."),
    ("Q3 Wealth Allocation", "Wealth", "BBRM", "2025Q3", 95, 17, 17.9, 0.0, 6,
     "Wealth uptake slower for non-BBRM clients; advisor-led pitches outperformed email."),
    ("Q3 Deposit+ Campaign", "Deposit", "Mass", "2025Q3", 540, 162, 30.0, 30.0, 4,
     "High response on Mass with 30bps uplift; short 4-week window avoided fatigue."),
]


MARKET_TRENDS = [
    ("HKMA", "HKD Liquidity",
     "Aggregate Balance tightened slightly in March, reflecting front-loaded government issuance",
     "down", 3.2,
     "HKMA weekly monetary statistics show reduced interbank liquidity; NII margin pressure modest."),
    ("HKMA", "SME Lending",
     "SME loan growth rebounded 2.1% QoQ in Q1 2026 driven by trade-oriented sectors",
     "up", 2.1,
     "Latest HKMA SME Credit Survey points to resumed demand for trade finance and working capital."),
    ("HKMA", "Deposit Rates",
     "12M HKD time-deposit benchmark eased 15bps over the past month",
     "down", -0.15,
     "Deposit pricing competition cooling; room to tighten deposit concessions without losing share."),
    ("HKMA", "FX Volatility",
     "HKD/USD realized volatility up 18% MoM on cross-border flows",
     "up", 18.0,
     "Increased hedging demand expected from importers and exporters; FX forwards attractive."),
]


def clear_and_seed() -> None:
    init_db()
    conn = get_db_connection()
    cursor = conn.cursor()

    for table in (
        "sales_lead_notes",
        "sales_lead_events",
        "sales_leads",
        "campaign_approvals",
        "campaign_products",
        "campaigns",
        "clients",
        "rms",
        "products",
        "past_campaign_outcomes",
        "market_trends",
    ):
        cursor.execute(f"DELETE FROM {table}")
        cursor.execute(f"DELETE FROM sqlite_sequence WHERE name = '{table}'")

    # Products
    for code, name, category, pillar, desc, segs in PRODUCTS:
        cursor.execute(
            """INSERT INTO products (product_code, name, category, revenue_pillar, description, target_segments, base_rate_bps)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (code, name, category, pillar, desc, segs, random.choice([50, 80, 120, 150, 200])),
        )

    # RMs
    for name, pool, loc in RM_NAMES:
        cursor.execute(
            """INSERT INTO rms (name, segment_pool, location, grade, years_experience, industries_focus, capacity_limit)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                name,
                pool,
                loc,
                random.choice(["Senior", "Lead", "Principal"]),
                random.randint(3, 18),
                ",".join(random.sample(INDUSTRIES, 3)),
                10,
            ),
        )

    # Clients
    cursor.execute("SELECT id, name, segment_pool FROM rms WHERE segment_pool = 'BBRM'")
    bbrm_rms = [dict(r) for r in cursor.fetchall()]
    total_clients = 120
    for i in range(1, total_clients + 1):
        segment = weighted_segment()
        industry = random.choice(INDUSTRIES)
        location = random.choice(LOCATIONS)
        revenue = random.choice([8_000_000, 15_000_000, 30_000_000, 80_000_000, 250_000_000])
        employees = random.choice([15, 30, 80, 200, 500])
        dedicated_rm_id = random.choice(bbrm_rms)["id"] if segment == "BBRM" and bbrm_rms else None
        existing = random.sample([p[0] for p in PRODUCTS], random.randint(0, 2))
        last_deal_days = random.randint(30, 540)
        engagement = round(random.uniform(0.2, 0.95), 2)
        credit = random.choice(CREDIT_RATINGS)
        name = f"{industry.split()[0]} {random.choice(['Holdings','Group','Industries','Enterprises','Partners','Ventures'])} {i:03d}"
        description = (
            f"{industry} company in {location} with HKD {revenue/1_000_000:.0f}M annual revenue, "
            f"{employees} staff, credit rating {credit}. Engagement score {engagement}."
        )
        cursor.execute(
            """INSERT INTO clients
               (name, industry, location, annual_revenue_hkd, employee_count, segment, dedicated_rm_id,
                relationship_stage, credit_rating, existing_products, last_deal_at, engagement_score, description)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                name, industry, location, revenue, employees, segment, dedicated_rm_id,
                random.choice(["prospect", "active", "dormant"]),
                credit, json.dumps(existing),
                (datetime.utcnow() - timedelta(days=last_deal_days)).isoformat(),
                engagement, description,
            ),
        )

    # Past outcomes
    for row in PAST_OUTCOMES:
        cursor.execute(
            """INSERT INTO past_campaign_outcomes
               (campaign_name, product_category, target_segment, quarter,
                leads_total, leads_won, response_rate_pct, avg_rate_adjustment_bps,
                promotion_weeks, summary)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            row,
        )

    # Market trends
    for source, topic, headline, direction, magnitude, summary in MARKET_TRENDS:
        cursor.execute(
            """INSERT INTO market_trends (source, topic, headline, signal_direction, magnitude_pct, summary)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (source, topic, headline, direction, magnitude, summary),
        )

    conn.commit()
    conn.close()

    print(f"Seeded {total_clients} clients, {len(PRODUCTS)} products, {len(RM_NAMES)} RMs, "
          f"{len(PAST_OUTCOMES)} past campaigns, {len(MARKET_TRENDS)} market trends.")


if __name__ == "__main__":
    clear_and_seed()
