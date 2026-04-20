-- poc3 schema. Core tables: Client, Product, Campaign, RM, SalesLead.
-- Supporting tables: campaign_products, campaign_approvals, sales_lead_notes, sales_lead_events, past_campaign_outcomes.

CREATE TABLE IF NOT EXISTS clients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    industry TEXT NOT NULL,
    location TEXT NOT NULL,
    annual_revenue_hkd REAL NOT NULL DEFAULT 0,
    employee_count INTEGER NOT NULL DEFAULT 0,
    -- Segment: BBRM (dedicated RM), BBPM (pool-managed), Mass (no RM)
    segment TEXT NOT NULL DEFAULT 'Mass',
    -- Only populated when segment = 'BBRM'
    dedicated_rm_id INTEGER,
    relationship_stage TEXT NOT NULL DEFAULT 'prospect',
    credit_rating TEXT,                   -- e.g. AAA / AA / A / BBB / BB
    existing_products TEXT,               -- JSON array of product codes
    last_deal_at TIMESTAMP,
    engagement_score REAL DEFAULT 0.5,    -- 0..1, behavioural score
    description TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (dedicated_rm_id) REFERENCES rms (id)
);

CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_code TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    category TEXT NOT NULL,               -- e.g. Lending, Deposit, Trade, Wealth
    revenue_pillar TEXT NOT NULL,         -- NII / Non-II
    description TEXT NOT NULL,
    target_segments TEXT NOT NULL DEFAULT 'BBRM,BBPM,Mass',  -- CSV
    base_rate_bps REAL DEFAULT 0          -- bps or price anchor
);

CREATE TABLE IF NOT EXISTS rms (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    -- RM's assigned segment pool: BBRM or BBPM (Mass has no RMs)
    segment_pool TEXT NOT NULL DEFAULT 'BBPM',
    location TEXT NOT NULL,
    grade TEXT NOT NULL,
    years_experience INTEGER NOT NULL DEFAULT 0,
    industries_focus TEXT NOT NULL DEFAULT '',  -- CSV
    capacity_limit INTEGER NOT NULL DEFAULT 10,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS campaigns (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    created_by_user TEXT NOT NULL DEFAULT 'product_user',
    entry_mode TEXT NOT NULL DEFAULT 'blank',  -- blank | ai
    -- Client selection
    selection_criteria TEXT NOT NULL DEFAULT '',
    criteria_rationale TEXT NOT NULL DEFAULT '',  -- JSON list of rationale items
    generated_sql TEXT NOT NULL DEFAULT '',
    matched_client_count INTEGER DEFAULT 0,
    -- Business case (JSON: structured 10 fields)
    business_case_json TEXT NOT NULL DEFAULT '{}',
    business_case_rationale TEXT NOT NULL DEFAULT '',  -- JSON list (internal vs external tagged)
    -- Status: in_progress | pending_approval | approved | rejected | abandoned
    status TEXT NOT NULL DEFAULT 'in_progress',
    approval_comment TEXT,
    approved_by TEXT,
    approved_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS campaign_products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    FOREIGN KEY (campaign_id) REFERENCES campaigns (id) ON DELETE CASCADE,
    FOREIGN KEY (product_id) REFERENCES products (id)
);

CREATE TABLE IF NOT EXISTS campaign_approvals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER NOT NULL,
    decision TEXT NOT NULL,  -- submit | approve | reject
    actor TEXT NOT NULL,
    comment TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (campaign_id) REFERENCES campaigns (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS sales_leads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER NOT NULL,
    client_id INTEGER NOT NULL,
    assigned_rm_id INTEGER,
    -- How the lead is being handled: 'RM' (goes to a BBRM/BBPM relationship
    -- manager with full workflow) or 'CCC' (Mass-segment leads routed to
    -- Call Centre, no RM workflow). NULL while unassigned.
    dispatch_channel TEXT,
    -- Status: unassigned | assigned | in_progress | rejected | won | lost
    status TEXT NOT NULL DEFAULT 'unassigned',
    lead_score REAL DEFAULT 0.0,              -- 0..1 acceptance likelihood
    score_rationale TEXT NOT NULL DEFAULT '',
    lead_insight TEXT NOT NULL DEFAULT '',    -- short rationale (why good lead)
    client_background TEXT NOT NULL DEFAULT '',  -- campaign-relevant highlights
    sla_due_at TIMESTAMP,
    outcome_note TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (campaign_id) REFERENCES campaigns (id) ON DELETE CASCADE,
    FOREIGN KEY (client_id) REFERENCES clients (id),
    FOREIGN KEY (assigned_rm_id) REFERENCES rms (id)
);

CREATE TABLE IF NOT EXISTS sales_lead_notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sales_lead_id INTEGER NOT NULL,
    author TEXT NOT NULL DEFAULT 'rm',
    note_text TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (sales_lead_id) REFERENCES sales_leads (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS sales_lead_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sales_lead_id INTEGER NOT NULL,
    event_type TEXT NOT NULL,
    event_payload TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (sales_lead_id) REFERENCES sales_leads (id) ON DELETE CASCADE
);

-- Past campaign outcomes used by the Past Records Analysis Agent for recommendations.
CREATE TABLE IF NOT EXISTS past_campaign_outcomes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_name TEXT NOT NULL,
    product_category TEXT NOT NULL,
    target_segment TEXT NOT NULL,
    quarter TEXT NOT NULL,                 -- e.g. 2025Q1
    leads_total INTEGER NOT NULL,
    leads_won INTEGER NOT NULL,
    response_rate_pct REAL NOT NULL,
    avg_rate_adjustment_bps REAL NOT NULL,
    promotion_weeks INTEGER NOT NULL,
    summary TEXT NOT NULL
);

-- External market trend signals (from one official source to start).
CREATE TABLE IF NOT EXISTS market_trends (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL DEFAULT 'HKMA',
    topic TEXT NOT NULL,
    headline TEXT NOT NULL,
    signal_direction TEXT NOT NULL,   -- up | down | neutral
    magnitude_pct REAL DEFAULT 0,
    captured_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    summary TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_leads_campaign ON sales_leads (campaign_id);
CREATE INDEX IF NOT EXISTS idx_leads_rm ON sales_leads (assigned_rm_id);
CREATE INDEX IF NOT EXISTS idx_leads_status ON sales_leads (status);
CREATE INDEX IF NOT EXISTS idx_clients_segment ON clients (segment);
