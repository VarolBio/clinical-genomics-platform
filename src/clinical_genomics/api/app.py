"""FastAPI application for clinician workflow."""

from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from clinical_genomics.registry.db import init_db
from clinical_genomics.workflow.models import StructuredOutcome
from clinical_genomics.workflow.service import (
    WorkflowError,
    approve_alert,
    clear_review_queue,
    edit_and_approve_draft,
    generate_draft_for_alert,
    get_case_detail,
    get_review_queue,
    list_audit_trail,
    record_outcome,
    reject_alert,
    reject_draft,
    send_to_patient,
)

WEB_DIR = Path(__file__).resolve().parent.parent / "web" / "static"


class ActorBody(BaseModel):
    actor: str


class RejectBody(BaseModel):
    actor: str
    reason: str | None = None


class DraftApproveBody(BaseModel):
    actor: str
    clinician_text: str | None = None
    patient_text: str | None = None


class SendBody(BaseModel):
    actor: str
    delivery_method: str = "secure_portal"
    confirm: bool = False


class OutcomeBody(BaseModel):
    case_id: str
    alert_id: str
    patient_recontacted: bool
    recorded_by: str
    recontact_method: str | None = None
    clinical_action_taken: str | None = None
    notes: str | None = None


def create_app(database_url: str | None = None):
    init_db(database_url)
    app = FastAPI(title="Clinical Genomics Platform", version="0.5.0")

    @app.get("/api/queue")
    def api_queue():
        return [item.model_dump(mode="json") for item in get_review_queue(database_url)]

    @app.get("/api/cases/{alert_id}")
    def api_case(alert_id: str, actor: str | None = None):
        detail = get_case_detail(alert_id, actor=actor, database_url=database_url)
        if detail is None:
            raise HTTPException(404, "Case not found")
        return detail.model_dump(mode="json")

    @app.post("/api/alerts/{alert_id}/approve")
    def api_approve_alert(alert_id: str, payload: ActorBody):
        try:
            alert = approve_alert(alert_id, payload.actor, database_url)
            return alert.model_dump(mode="json")
        except WorkflowError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.post("/api/alerts/{alert_id}/reject")
    def api_reject_alert(alert_id: str, payload: RejectBody):
        try:
            reject_alert(alert_id, payload.actor, reason=payload.reason, database_url=database_url)
            return {"status": "rejected"}
        except WorkflowError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.post("/api/alerts/{alert_id}/generate-draft")
    def api_generate_draft(alert_id: str, payload: ActorBody):
        try:
            draft = generate_draft_for_alert(alert_id, payload.actor, database_url)
            return draft.model_dump(mode="json")
        except WorkflowError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.post("/api/queue/clear")
    def api_clear_queue():
        counts = clear_review_queue(database_url)
        return {"cleared": counts, "total": sum(counts.values())}

    @app.post("/api/drafts/{draft_id}/approve")
    def api_approve_draft(draft_id: str, payload: DraftApproveBody):
        try:
            draft = edit_and_approve_draft(
                draft_id,
                payload.actor,
                clinician_text=payload.clinician_text,
                patient_text=payload.patient_text,
                database_url=database_url,
            )
            return draft.model_dump(mode="json")
        except WorkflowError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.post("/api/drafts/{draft_id}/reject")
    def api_reject_draft(draft_id: str, payload: RejectBody):
        try:
            draft = reject_draft(draft_id, payload.actor, reason=payload.reason, database_url=database_url)
            return draft.model_dump(mode="json")
        except WorkflowError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.post("/api/drafts/{draft_id}/send")
    def api_send(draft_id: str, payload: SendBody):
        try:
            record = send_to_patient(
                draft_id,
                payload.actor,
                delivery_method=payload.delivery_method,
                confirm=payload.confirm,
                database_url=database_url,
            )
            return record.model_dump(mode="json")
        except WorkflowError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.post("/api/outcomes")
    def api_outcome(payload: OutcomeBody):
        outcome = StructuredOutcome(
            outcome_id=str(uuid.uuid4()),
            case_id=payload.case_id,
            alert_id=payload.alert_id,
            patient_recontacted=payload.patient_recontacted,
            recontact_method=payload.recontact_method,
            clinical_action_taken=payload.clinical_action_taken,
            notes=payload.notes,
            recorded_by=payload.recorded_by,
        )
        return record_outcome(outcome, database_url).model_dump(mode="json")

    @app.get("/api/audit/{alert_id}")
    def api_audit(alert_id: str):
        return [e.model_dump(mode="json") for e in list_audit_trail(alert_id=alert_id, database_url=database_url)]

    if WEB_DIR.is_dir():
        app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")

        @app.get("/")
        def index():
            return FileResponse(WEB_DIR / "index.html")

    return app
