# Commercial Banking AI - PoC v3

An AI-powered web app for **campaign creation, approval, sales lead generation, RM assignment, and performance tracking** in commercial banking.

This PoC is a ground-up revamp of the earlier `commercial-banking-ai-poc`. It adds:

- Campaign authoring with Blank or AI entry modes (Agent 1 + 3).
- Natural-language selection criteria -> SQL client retrieval (Agent 2).
- Internal past-records + external HKMA trend evidence for business case (Agents 3.1 / 3.2).
- Compliance & Policy Guardrail (Agent 4).
- Automated sales-lead generation after approval with per-lead scoring, rationale, background, and RM dispatch (Agents 5 / 6 / 7 / 8).
- RM note-taking with AI Rephrase (Agent 9).
- A single Orchestrator agent coordinating the workflow (Agent 10).
- Role-based UI: **Manager**, **Product User**, **RM**.
- 3 tabs: Campaign / Sales Lead / Dashboard.

## Tech Stack

- FastAPI + Uvicorn
- SQLite
- Jinja2 + vanilla JS single-page UI
- google-adk + litellm (optional LLM backing; deterministic fallbacks always work)

## Project Structure

```
poc3/
├── main.py                             # uvicorn entrypoint
├── requirements.txt
├── .env.example
├── app/
│   ├── main.py                         # FastAPI routes
│   ├── agents/
│   │   ├── base.py                     # LLM helper + deterministic fallback
│   │   ├── campaign_rule_copilot.py    # Agent 1
│   │   ├── text_to_sql.py              # Agent 2
│   │   ├── business_case.py            # Agent 3
│   │   ├── past_records.py             # Agent 3.1
│   │   ├── market_trends.py            # Agent 3.2
│   │   ├── compliance_guardrail.py     # Agent 4
│   │   ├── lead_scoring.py             # Agent 5
│   │   ├── rm_pool.py                  # Agent 6
│   │   ├── lead_insights.py            # Agent 7
│   │   ├── client_background.py        # Agent 8
│   │   ├── rephrase.py                 # Agent 9
│   │   └── orchestrator.py             # Agent 10
│   ├── db/
│   │   ├── database.py
│   │   ├── schema.sql                  # Client / Product / Campaign / RM / SalesLead + support tables
│   │   └── repositories/
│   ├── services/
│   │   ├── campaign_service.py         # lifecycle: create/save/submit/approve/reject/abandon
│   │   ├── lead_generation_service.py  # post-approval lead generation + dispatch
│   │   └── dashboard_service.py        # data-driven metrics (no AI)
│   ├── templates/index.html            # single-page app
│   └── static/
│       ├── css/app.css
│       └── js/app.js
└── scripts/
    └── seed_data.py                    # realistic synthetic data (120 clients, 10 RMs, past campaigns, HKMA trends)
```

## Quick Start

```bash
cd poc3
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python scripts/seed_data.py
python main.py
# open http://localhost:8020
```

### Enable LLM (optional)

Set `OPENROUTER_API_KEY` and `ENABLE_LLM=1` in `.env`. Without these the PoC
runs fully on deterministic fallbacks (recommended for offline demos).

## Demo Walkthrough

1. **Product User - Create campaign**
   - Click **+ New Campaign** -> choose **AI Proposal** or **Blank**.
   - In AI Proposal mode, pick a product category + target segment; the
     orchestrator drafts selection criteria + business case with rationale.
   - Edit/refine criteria using the mini-prompt ("show me HK Island
     manufacturers without trade finance").
   - Click **Generate client list** to run text-to-SQL, see match count,
     download CSV.
   - Refine the business case via mini-prompt; expandable rationale
     distinguishes internal vs external evidence.
   - **Submit for approval** (compliance agent blocks on policy issues).

2. **Manager - Approve / reject**
   - Switch role to **Manager**, open a pending campaign.
   - See products, selection criteria (with match count, no prompt, no CSV),
     and business case (no prompt).
   - Approve with optional comment -> **lead generation kicks off automatically**:
     one sales lead per matched client, each scored, explained, and dispatched
     per segment rules.

3. **RM - Work the leads**
   - Switch role to **RM**, pick an RM; only that RM's leads show.
   - Open a lead: see lead insight, score + rationale, client background,
     campaign details.
   - **Accept** / **Reject** when status is Assigned.
   - When In Progress: add/edit notes with **AI Rephrase**, then **Close case**
     as Won or Lost with outcome note.

4. **Dashboard**
   - Manager: global utilisation / win rate, top campaigns, top RMs.
   - RM: personal utilisation & win rate, but top campaigns/RMs remain global.

## Segment assignment rules

- **BBRM** clients -> their dedicated RM only.
- **BBPM** clients -> best-fit RM in BBPM pool (industry, location, load).
- **Mass** clients -> no RM; leads stay unassigned.
- Every RM capped at **10** Assigned + In Progress leads.

## Agent summary

| # | Agent | Role |
|---|---|---|
| 1 | Campaign Rule Co-Pilot | Refine NL selection criteria with rationale |
| 2 | Text-to-SQL Client Retrieval | Translate criteria to safe SQL + return rows + CSV |
| 3 | Business Case & Recommendation | Combine internal + external evidence |
| 3.1 | Past Records Analysis | Anchors from historical campaigns |
| 3.2 | External Market Trends | HKMA signals (one official source) |
| 4 | Compliance & Policy Guardrail | Block submission on policy issues |
| 5 | Sales Lead Scoring | 0..1 acceptance likelihood + rationale |
| 6 | RM Pool | Segment-aware dispatch with capacity cap |
| 7 | AI Sales Lead Insights | Short "why this lead" rationale |
| 8 | Client Background | Campaign-relevant client highlights |
| 9 | AI Rephrase | RM note clarity without meaning loss |
| 10 | Orchestrator | Coordinates all of the above |
