import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from app.agents import orchestrator, rephrase, text_to_sql
from app.db.database import init_db
from app.db.repositories.campaigns import delete_campaign, get_campaign, list_campaigns
from app.db.repositories.clients import list_clients
from app.db.repositories.products import list_products
from app.db.repositories.rms import list_rms
from app.db.repositories.sales_leads import (
    add_event,
    add_note,
    delete_note,
    delete_sales_lead,
    get_sales_lead,
    list_sales_leads,
    update_note,
    update_sales_lead,
)
from app.services import (
    campaign_service,
    dashboard_service,
    dispatch_service,
    lead_generation_service,
)


BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


app = FastAPI(title="Commercial Banking Revenue & Leads PoC v3")
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
init_db()


# ------------------------- Pydantic schemas -------------------------


class CampaignUpsertRequest(BaseModel):
    # Intentionally permissive types so LLM-generated payloads never 422.
    # Normalisation happens inside the agents and services.
    name: Optional[str] = None
    entry_mode: Optional[str] = None
    product_ids: Optional[List[int]] = None
    selection_criteria: Optional[str] = None
    criteria_rationale: Optional[List[Any]] = None
    generated_sql: Optional[str] = None
    matched_client_count: Optional[int] = None
    business_case: Optional[Dict[str, Any]] = None
    business_case_rationale: Optional[List[Any]] = None
    created_by_user: Optional[str] = None


class RefineCriteriaRequest(BaseModel):
    current_criteria: str = ""
    user_intent: str = ""
    product_ids: Optional[List[int]] = None


class RetrieveClientsRequest(BaseModel):
    criteria: str


class RefineBusinessCaseRequest(BaseModel):
    current_case: Optional[Dict[str, Any]] = None
    user_intent: str = ""
    product_category: Optional[str] = None
    target_segment: Optional[str] = None
    expected_lead_count: Optional[int] = None
    product_ids: Optional[List[int]] = None


class AiProposeRequest(BaseModel):
    product_category: str
    target_segment: str


class ApprovalRequest(BaseModel):
    actor: str = "manager"
    comment: Optional[str] = None


class NoteRequest(BaseModel):
    note_text: str


class CloseCaseRequest(BaseModel):
    outcome: str  # won | lost
    outcome_note: Optional[str] = None


class RephraseRequest(BaseModel):
    text: str


class BulkDeleteRequest(BaseModel):
    ids: List[int]
    role: str = "manager"


class DispatchRequest(BaseModel):
    lead_ids: List[int]
    role: str = "manager"


# ------------------------- Views -------------------------


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})


# ------------------------- Reference data -------------------------


@app.get("/api/products")
def products_api():
    return list_products()


@app.get("/api/rms")
def rms_api():
    return list_rms()


@app.get("/api/clients")
def clients_api():
    return list_clients(limit=500)


# ------------------------- Campaigns -------------------------


@app.get("/api/campaigns")
def campaigns_api(status: Optional[str] = None):
    return list_campaigns(status=status)


@app.get("/api/campaigns/{campaign_id}")
def campaign_detail_api(campaign_id: int):
    campaign = get_campaign(campaign_id)
    if not campaign:
        raise HTTPException(status_code=404, detail="campaign_not_found")
    return campaign


@app.post("/api/campaigns")
def create_campaign_api(payload: CampaignUpsertRequest):
    data = payload.model_dump(exclude_none=True)
    new_id = campaign_service.create(data)
    return {"status": "success", "campaign_id": new_id}


@app.put("/api/campaigns/{campaign_id}")
def update_campaign_api(campaign_id: int, payload: CampaignUpsertRequest):
    data = payload.model_dump(exclude_none=True)
    try:
        campaign_service.save(campaign_id, data)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"status": "success"}


@app.post("/api/campaigns/{campaign_id}/submit")
def submit_campaign_api(campaign_id: int, payload: ApprovalRequest):
    try:
        result = campaign_service.submit(campaign_id, actor=payload.actor)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return result


@app.post("/api/campaigns/{campaign_id}/approve")
def approve_campaign_api(campaign_id: int, payload: ApprovalRequest):
    try:
        result = campaign_service.approve(campaign_id, actor=payload.actor, comment=payload.comment)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    lead_result = lead_generation_service.generate_for_campaign(campaign_id)
    result["lead_generation"] = lead_result
    return result


@app.post("/api/campaigns/{campaign_id}/reject")
def reject_campaign_api(campaign_id: int, payload: ApprovalRequest):
    try:
        return campaign_service.reject(campaign_id, actor=payload.actor, comment=payload.comment)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.delete("/api/campaigns/{campaign_id}")
def delete_campaign_api(campaign_id: int, role: str = "manager"):
    if role != "manager":
        raise HTTPException(status_code=403, detail="only_manager_can_delete")
    deleted = delete_campaign(campaign_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="campaign_not_found")
    return {"status": "success", "deleted_campaign_id": campaign_id}


@app.post("/api/campaigns/bulk_delete")
def bulk_delete_campaigns_api(payload: BulkDeleteRequest):
    if payload.role != "manager":
        raise HTTPException(status_code=403, detail="only_manager_can_delete")
    deleted = [cid for cid in payload.ids if delete_campaign(int(cid))]
    return {"status": "success", "deleted_ids": deleted}


@app.post("/api/campaigns/{campaign_id}/abandon")
def abandon_campaign_api(campaign_id: int, payload: ApprovalRequest):
    try:
        return campaign_service.abandon(campaign_id, actor=payload.actor)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# ------------------------- Agent-driven AI endpoints -------------------------


@app.post("/api/ai/propose_campaign")
def ai_propose_api(payload: AiProposeRequest):
    return orchestrator.propose_ai_campaign(
        product_category=payload.product_category,
        target_segment=payload.target_segment,
    )


@app.post("/api/ai/refine_criteria")
def ai_refine_criteria_api(payload: RefineCriteriaRequest):
    products = []
    if payload.product_ids:
        from app.db.repositories.products import get_products_by_ids
        products = get_products_by_ids(payload.product_ids)
    intent = (payload.user_intent or "").strip() or \
        "No free-text prompt. Align the criteria with the selected products."
    return orchestrator.refine_criteria(payload.current_criteria, intent, products)


@app.post("/api/ai/retrieve_clients")
def ai_retrieve_clients_api(payload: RetrieveClientsRequest):
    result = orchestrator.retrieve_clients(payload.criteria)
    return {
        "sql": result["sql"],
        "total": result["total"],
        "sample_rows": result["rows"][:25],
        "has_more": len(result["rows"]) > 25,
    }


@app.post("/api/ai/clients_csv", response_class=PlainTextResponse)
def ai_clients_csv_api(payload: RetrieveClientsRequest):
    result = text_to_sql.retrieve_clients(payload.criteria)
    return PlainTextResponse(
        text_to_sql.to_csv(result["rows"]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="clients.csv"'},
    )


@app.post("/api/ai/refine_business_case")
def ai_refine_business_case_api(payload: RefineBusinessCaseRequest):
    product_category = payload.product_category
    products = []
    if payload.product_ids:
        from app.db.repositories.products import get_products_by_ids
        products = get_products_by_ids(payload.product_ids)
        if products and not product_category:
            product_category = products[0].get("category")
    intent = (payload.user_intent or "").strip() or \
        "No free-text prompt. Align the business case with the currently selected products."
    return orchestrator.refine_business_case(
        current_case=payload.current_case,
        user_intent=intent,
        product_category=product_category,
        target_segment=payload.target_segment,
        expected_lead_count=payload.expected_lead_count,
        products=products,
    )


@app.post("/api/ai/rephrase")
def ai_rephrase_api(payload: RephraseRequest):
    return {"rephrased": rephrase.rephrase(payload.text)}


# ------------------------- Sales leads -------------------------


@app.get("/api/sales_leads")
def sales_leads_api(
    role: str = "manager",
    rm_id: Optional[int] = None,
    campaign_id: Optional[int] = None,
    status: Optional[str] = None,
):
    return list_sales_leads(role=role, rm_id=rm_id, campaign_id=campaign_id, status=status)


@app.get("/api/sales_leads/{lead_id}")
def sales_lead_detail_api(lead_id: int):
    lead = get_sales_lead(lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="lead_not_found")
    return lead


@app.post("/api/sales_leads/{lead_id}/accept")
def accept_lead_api(lead_id: int):
    lead = get_sales_lead(lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="lead_not_found")
    if lead["status"] != "assigned":
        raise HTTPException(status_code=400, detail=f"cannot_accept_in_status_{lead['status']}")
    update_sales_lead(lead_id, {"status": "in_progress"})
    add_event(lead_id, "lead_accepted", {})
    return {"status": "in_progress"}


@app.post("/api/sales_leads/{lead_id}/reject")
def reject_lead_api(lead_id: int):
    lead = get_sales_lead(lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="lead_not_found")
    if lead["status"] != "assigned":
        raise HTTPException(status_code=400, detail=f"cannot_reject_in_status_{lead['status']}")
    update_sales_lead(lead_id, {"status": "rejected"})
    add_event(lead_id, "lead_rejected", {})
    return {"status": "rejected"}


@app.post("/api/sales_leads/{lead_id}/close")
def close_lead_api(lead_id: int, payload: CloseCaseRequest):
    if payload.outcome not in ("won", "lost"):
        raise HTTPException(status_code=400, detail="outcome_must_be_won_or_lost")
    lead = get_sales_lead(lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="lead_not_found")
    if lead["status"] != "in_progress":
        raise HTTPException(status_code=400, detail=f"cannot_close_in_status_{lead['status']}")
    update_sales_lead(lead_id, {
        "status": payload.outcome,
        "outcome_note": payload.outcome_note or "",
    })
    add_event(lead_id, "case_closed", {
        "outcome": payload.outcome,
        "outcome_note": payload.outcome_note or "",
    })
    return {"status": payload.outcome}


@app.delete("/api/sales_leads/{lead_id}")
def delete_sales_lead_api(lead_id: int, role: str = "manager"):
    if role != "manager":
        raise HTTPException(status_code=403, detail="only_manager_can_delete")
    deleted = delete_sales_lead(lead_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="lead_not_found")
    return {"status": "success", "deleted_lead_id": lead_id}


@app.post("/api/sales_leads/bulk_delete")
def bulk_delete_leads_api(payload: BulkDeleteRequest):
    if payload.role != "manager":
        raise HTTPException(status_code=403, detail="only_manager_can_delete")
    deleted = [lid for lid in payload.ids if delete_sales_lead(int(lid))]
    return {"status": "success", "deleted_ids": deleted}


@app.post("/api/sales_leads/dispatch")
def dispatch_leads_api(payload: DispatchRequest):
    if payload.role != "manager":
        raise HTTPException(status_code=403, detail="only_manager_can_dispatch")
    return dispatch_service.dispatch_leads(payload.lead_ids)


@app.post("/api/sales_leads/{lead_id}/notes")
def add_note_api(lead_id: int, payload: NoteRequest):
    lead = get_sales_lead(lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="lead_not_found")
    note_id = add_note(lead_id, payload.note_text, author="rm")
    return {"status": "success", "note_id": note_id}


@app.put("/api/sales_leads/{lead_id}/notes/{note_id}")
def update_note_api(lead_id: int, note_id: int, payload: NoteRequest):
    update_note(note_id, payload.note_text)
    return {"status": "success"}


@app.delete("/api/sales_leads/{lead_id}/notes/{note_id}")
def delete_note_api(lead_id: int, note_id: int):
    delete_note(note_id)
    return {"status": "success"}


# ------------------------- Dashboard -------------------------


@app.get("/api/dashboard")
def dashboard_api(role: str = "manager", rm_id: Optional[int] = None):
    return dashboard_service.metrics(role=role, rm_id=rm_id)
