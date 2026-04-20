# POC Build Spec (Strict)

## 1) Project Setup

- Create a new folder: `poc3`
- Build an AI-powered web app for:
  - Campaign creation
  - Campaign approval
  - Sales lead generation
  - RM dispatch
  - Sales lead execution tracking
  - Dashboard reporting

---

## 2) In-Scope Agents

1. **Campaign Rule Co-Pilot Agent**
   - Drafts/refines client selection criteria from user prompts.
   - Provides rationale for each refinement.

2. **Text-to-SQL Client Retrieval Agent**
   - Converts finalized client selection criteria to SQL.
   - Returns matched client count and CSV-ready client list.

3. **Business Case & Recommendation Agent**
   - Drafts/refines business case fields.
   - Uses internal history + external trend inputs.
   - Provides explainable recommendations.

3.1 **Past Records Analysis Agent**

- Analyzes historical campaign records to support business case logic.

3.2 **External Market Trends Agent**

- Uses one official external source initially.
- Supplies trend signals for business case recommendations.

4. **Compliance & Policy Guardrail Agent**
   - Checks campaign and recommendation outputs for policy/compliance alignment.

5. **Sales Lead Scoring Agent**
   - Scores each campaign-client lead on likelihood to accept offer.

6. **RM Pool Agent**
   - Assigns leads to RMs using segment and capacity constraints.

7. **AI Sales Lead Insights Agent**
   - Produces short rationale for why each lead is a good fit.

8. **Client Background Agent**
   - Produces campaign-relevant client background highlights.

9. **AI Rephrase Agent**
   - Rephrases RM notes while preserving original meaning.

10. **Orchestrator Agent**

- Coordinates all agents and workflow sequencing.

---

## 3) Data Model (Minimum Tables)

1. `Client`
2. `Product`
3. `Campaign`
4. `RM`
5. `SalesLead`

---

## 4) Roles and Access Control

### Manager

- Can view dashboard.
- Can view all campaigns across statuses.
- Can approve/reject campaigns.
- Can edit campaign name.
- Cannot edit non-name campaign content.
- Can view all sales leads.
- Can dispatch unassigned sales leads.
- Can perform manager-only bulk delete actions on campaign and sales lead tables.

### Product User

- Can create/edit/submit/view campaigns.
- Cannot view dashboard.
- Cannot view sales leads.

### RM

- Can view only their own sales leads.
- Can view dashboard:
  - own utilization/win metrics,
  - global top campaigns/top RMs.

---

## 5) Functional Modules

## A. Campaign Tab

### A1. Campaign List

- Show table of existing campaigns.
- Provide action to create campaign.
- Campaign table supports sorting and filtering.
- Manager can multi-select and bulk-delete campaign records.
- Replace `Matched Clients` display with:
  - `Target Clients`,
  - `Cases Assigned`.

### A2. Create Campaign Entry Modes

- Campaign creation is a two-step flow:
  1) user selects a creation mode,  
  2) user clicks a single `Create` button to trigger creation.
- **Blank Proposal**: no prefilled content.
- **AI Proposal**: prefilled campaign suggestion based on client base and products, including:
  - proposed client selection criteria,
  - proposed business case,
  - expandable AI rationale.

### A3. Create Campaign Sections

1. Define product(s)
2. Client selection
3. Business case

### A4. Client Selection Requirements

- Free-text criteria editable by user and AI.
- Mini prompt input for user to request refinement (prompt is optional).
- AI refinement must rewrite based on current context, rather than appending conflicting rules.
- AI refinement must always consider current selected products.
- AI updates criteria and shows expandable rationale.
- Criteria display should render clean text (no literal list wrappers such as `[]` or quoted list strings).
- “Generate client list” action:
  - invoke text-to-SQL,
  - return total client count,
  - return downloadable CSV with relevant client fields.
- Parser behavior should avoid contradictory stacking from repeated refines (new intent overrides conflicting prior constraints).
- Text-to-SQL criteria handling should tolerate common LLM output styles (bullet formats and quoted/list-like criteria text).

### A5. Business Case Requirements

- Structured editable form (example: 10 fields with 10 values).
- Mini prompt to refine business case (prompt is optional).
- AI refinement must rewrite based on current context, rather than appending stale details.
- AI refinement must always consider current selected products.
- AI recommendations must be explainable and grounded in:
  - internal past campaign experience,
  - external market trends.
- Expandable rationale must indicate internal vs external evidence.
- Business case may include:
  - rate adjustments,
  - promotion period,
  - progressive milestone incentives,
  - expected response rate,
  - objective/expected outcome.

### A6. Campaign Submission and Approval

- Product user finalizes and submits campaign for approval.
- Submitted campaign is locked from editing for Product user.
- Once submitted, the submit action must no longer be clickable.
- Manager pending-approval view shows only:
  1. selected product(s),
  2. selection criteria + total clients (no prompt box, no CSV),
  3. business case (no prompt box),
  4. approve/reject buttons + optional comments.
- If rejected:
  - Product user can view manager comments,
  - choose abandon or revise and resubmit.

### A7. Campaign Statuses

- `In Progress`
- `Pending Approval`
- `Rejected`
- `Abandon`
- `Approved`

### A8. Post-Approval Lead Creation

- On approval, create sales leads where:
  - **1 Campaign + 1 Client = 1 SalesLead**
- Approved campaign detail should show a generated sales lead summary (including statuses) and a direct path to view those leads.

### A9. Post-Approval AI Actions

For each lead:

1. Generate acceptance likelihood score.
2. Generate short lead rationale (client-campaign fit).
3. Generate campaign-relevant client background summary.

### A10. RM Dispatch Rules

- Assign leads based on availability and constraints:
  1. BBRM clients -> only dedicated RM.
  2. BBPM clients -> RMs in BBPM segment.
  3. Mass clients -> assigned to `CCC` (call center), not RM workflow.
  4. RM workload cap -> max 10 `Assigned`/`In Progress` leads at a time.
- Manager can dispatch selected unassigned leads from the Sales Lead tab.

---

## B. Sales Lead Tab

### B1. Sales Lead List

- Show columns:
  - campaign,
  - client,
  - assignee (RM/CCC),
  - status,
  - SLA,
  - creation date.
- Sales Lead table supports sorting and filtering.
- Manager can multi-select and bulk-delete sales lead records.
- Manager can multi-select unassigned leads and dispatch them.

### B2. Sales Lead Statuses

- `Unassigned`
- `Assigned`
- `In Progress`
- `Rejected`
- `Won`
- `Lost`

### B3. Sales Lead Detail

Show:

1. Campaign + campaign product(s)
2. Lead rationale summary (why good lead)
   2.1 Lead score
3. Detailed campaign-relevant client background
4. Campaign details
- Client background and campaign detail sections should be presented in human-readable structured format (avoid dense raw formatting).

### B4. Status-Driven RM Actions

- If `Assigned`:
  - show `Accept` / `Reject`.
  - `Accept` -> `In Progress`
  - `Reject` -> `Rejected`
- Hide `Accept`/`Reject` in:
  - `Unassigned`, `In Progress`, `Rejected`, `Won`, `Lost`.
- If `In Progress`:
  - show notes table,
  - RM can create/edit/delete/save notes,
  - include `AI Rephrase` on note editing/creation,
  - show `Close Case` action:
    - select `Won` or `Lost`,
    - input free-text deal outcome.

---

## C. Dashboard Tab (No AI)

### C1. Metrics

- Overall utilization rate
- Overall win rate
- Top campaigns
- Top RMs

### C2. Scope Rules

- Manager view: all available quarter data.
- RM view:
  - own utilization rate + own win rate,
  - global top campaigns + global top RMs.

---

## D. Shared UX Behavior

- For async actions, UI should disable or block duplicate clicks while request is in flight.
- Async actions should show loading animation and stop loading indicator on API return (success or failure).
- Clicking `Back` from campaign detail or sales lead detail should return to the table and refresh the latest records.

---

## 6) User Stories with Acceptance Criteria

## Epic 1: Campaign Authoring (Product User)

### Story 1.1: Create campaign from Blank Proposal

**As a Product user, I want to start a campaign with empty fields so I can manually define it.**  
**Acceptance Criteria**

- Given Product user is on Campaign tab, when clicking “Add Campaign” and selecting “Blank Proposal”, then product/client selection/business case fields are empty and editable.
- Campaign is saved in `In Progress` until submitted.
- User must explicitly click `Create` after choosing a mode to trigger campaign creation.

### Story 1.2: Create campaign from AI Proposal

**As a Product user, I want AI to prefill a campaign so I can accelerate drafting.**  
**Acceptance Criteria**

- Selecting “AI Proposal” pre-populates product, client criteria, and business case suggestions.
- Each AI-generated section has expandable rationale.
- Product user can edit all prefilled fields before submission.
- User must explicitly click `Create` after choosing AI mode to trigger campaign creation.

### Story 1.3: Refine client criteria with AI

**As a Product user, I want to prompt AI to refine client criteria so I can target better.**  
**Acceptance Criteria**

- Client selection section has free-text criteria + mini prompt.
- Prompt is optional.
- AI updates criteria based on prompt, selected products, and current criteria context.
- Refinement rewrites/refines criteria instead of additive stacking.
- Updated output includes expandable rationale.

### Story 1.4: Generate client list from criteria

**As a Product user, I want to generate target clients from criteria so I can validate coverage.**  
**Acceptance Criteria**

- Clicking generate invokes text-to-SQL.
- UI returns total matched client count.
- UI provides downloadable CSV of relevant client fields.

### Story 1.5: Refine business case with AI

**As a Product user, I want AI help in business case drafting so recommendations are data-informed.**  
**Acceptance Criteria**

- Business case section is structured and editable.
- Prompt is optional.
- AI refinement uses selected products and current business case context.
- Refinement rewrites the business case instead of additive stacking.
- Rationale clearly references internal past records and external trend source.

### Story 1.6: Submit campaign for approval

**As a Product user, I want to submit finalized campaign for management review.**  
**Acceptance Criteria**

- Campaign cannot be submitted unless product(s), client criteria/list, and business case are present.
- On submit, status changes to `Pending Approval`.
- Product user can no longer edit submitted campaign.
- Submit action is no longer clickable once submission succeeds.

### Story 1.7: Handle rejection

**As a Product user, I want to see rejection comments and revise or abandon.**  
**Acceptance Criteria**

- Rejected campaigns show manager comments.
- Product user can choose `Abandon` or edit and resubmit.
- Resubmission returns status to `Pending Approval`.

---

## Epic 2: Campaign Approval (Manager)

### Story 2.1: Review pending campaign

**As a Manager, I want a focused approval view so I can make decisions quickly.**  
**Acceptance Criteria**

- Pending campaign view shows only:
  - selected products,
  - client selection criteria + total clients,
  - business case,
  - approve/reject controls + optional comment.
- Prompt boxes and CSV download are not shown.

### Story 2.2: View all campaigns as manager

**As a Manager, I want to view all campaigns across statuses so I can supervise full pipeline health.**  
**Acceptance Criteria**

- Manager campaign list is not restricted to pending approvals only.
- Manager can view In Progress, Pending Approval, Rejected, Abandon, and Approved campaigns.

### Story 2.3: Approve campaign

**As a Manager, I want approved campaigns to generate leads automatically.**  
**Acceptance Criteria**

- On approve, campaign status becomes `Approved`.
- System creates one `SalesLead` per campaign-client pair.
- Post-approval AI processing executes scoring, rationale, background, dispatch.

### Story 2.4: Reject campaign

**As a Manager, I want to reject with optional comments so Product can improve.**  
**Acceptance Criteria**

- Reject action sets status to `Rejected`.
- Optional comments are stored and visible to Product user.

### Story 2.5: Access generated leads from approved campaign

**As a Manager, I want to jump from approved campaign to generated sales leads so I can validate lead outcomes.**  
**Acceptance Criteria**

- Approved campaign view shows generated sales lead summary and status breakdown.
- Approved campaign view includes direct navigation to sales lead list scoped to that campaign.

---

## Epic 3: Sales Lead Lifecycle (RM)

### Story 3.1: View assigned leads

**As an RM, I want to see only my leads so I can focus on my workload.**  
**Acceptance Criteria**

- RM can only access leads assigned to them.
- Sales lead list includes campaign/client/status/SLA/creation date.

### Story 3.2: Review lead details

**As an RM, I want lead rationale, score, and client background so I can prepare outreach.**  
**Acceptance Criteria**

- Detail page shows campaign details, products, lead rationale, lead score, relevant client background.

### Story 3.3: Accept or reject assigned lead

**As an RM, I want to accept/reject only when lead is assigned.**  
**Acceptance Criteria**

- `Accept`/`Reject` visible only when status is `Assigned`.
- Accept -> `In Progress`.
- Reject -> `Rejected`.
- Buttons hidden for all other statuses.

### Story 3.4: Manage notes and close case

**As an RM, I want to keep notes and close cases with outcomes.**  
**Acceptance Criteria**

- Notes CRUD is available only in `In Progress`.
- `AI Rephrase` available for note text.
- `Close Case` available only in `In Progress`.
- Closing requires selecting `Won` or `Lost` and entering deal outcome text.

---

## Epic 4: Sales Lead Operations (Manager)

### Story 4.1: Dispatch selected unassigned leads

**As a Manager, I want to dispatch selected unassigned leads so routing can be completed quickly.**  
**Acceptance Criteria**

- Manager can multi-select unassigned leads and trigger dispatch.
- BBRM and BBPM clients dispatch to eligible RMs.
- Mass clients dispatch to `CCC` and do not enter RM workflow.
- Lead record clearly shows assignee label (`RM` name or `CCC`).

### Story 4.2: Manage table-level operations

**As a Manager, I want sorting/filtering and bulk actions so I can manage high lead volume efficiently.**  
**Acceptance Criteria**

- Campaign and Sales Lead tables support sorting and filtering.
- Manager can bulk-delete selected campaigns.
- Manager can bulk-delete selected sales leads.

---

## Epic 5: Dashboard and Reporting

### Story 5.1: Manager dashboard view

**As a Manager, I want full-quarter metrics across all data.**  
**Acceptance Criteria**

- Dashboard shows utilization rate, win rate, top campaigns, top RMs.
- All metrics use all available quarter data.

### Story 5.2: RM dashboard view

**As an RM, I want personal performance plus global leaderboards.**  
**Acceptance Criteria**

- Utilization and win rate use RM’s own records.
- Top campaigns and top RMs use global data.

---

## 7) Non-Functional Requirements

- Explainability is required for all AI-generated proposals/recommendations/rationales.
- Role-based access control must be enforced on all views/actions.
- Workflow state transitions must be deterministic and auditable.
- Keep AI and non-AI logic separated (Dashboard is data-only, no AI generation).
- For async actions, loading states must prevent duplicate submissions and be cleared on success/failure.
- Data rendering for lead insights/context should prioritize human readability.

---

## 8) Out of Scope (Current POC)

- Multiple external trend sources (start with one official source only).
- Advanced manager editing of submitted campaign content.
- Dedicated CCC operational workflow beyond assignment routing label.
