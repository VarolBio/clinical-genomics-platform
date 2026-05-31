"""FastAPI application for clinician workflow."""

from __future__ import annotations

from pathlib import Path

from clinical_genomics.registry.db import init_db

WEB_DIR = Path(__file__).resolve().parent.parent / "web" / "static"


def create_app(database_url: str | None = None):
    from fastapi import FastAPI, HTTPException
    from fastapi.responses import FileResponse
    from fastapi.staticfiles import StaticFiles
    from pydantic import BaseModel

    from clinical_genomics.workflow.models import StructuredOutcome
    from clinical_genomics.workflow.service import (
        WorkflowError,
        approve_alert,
        edit_and_approve_draft,
        get_case_detail,
        get_review_queue,
        list_audit_trail,
        record_outcome,
        reject_alert,
        reject_draft,
        send_to_patient,
    )

    init_db(database_url)
    app = FastAPI(title="Clinical Genomics Platform", version="0.5.0")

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
    def api_approve_alert(alert_id: str, body: ActorBody):
        try:
            alert = approve_alert(alert_id, body.actor, database_url)
            return alert.model_dump(mode="json")
        except WorkflowError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.post("/api/alerts/{alert_id}/reject")
    def api_reject_alert(alert_id: str, body: RejectBody):
        try:
            reject_alert(alert_id, body.actor, reason=body.reason, database_url=database_url)
            return {"status": "rejected"}
        except WorkflowError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.post("/api/drafts/{draft_id}/approve")
    def api_approve_draft(draft_id: str, body: DraftApproveBody):
        try:
            draft = edit_and_approve_draft(
                draft_id,
                body.actor,
                clinician_text=body.clinician_text,
                patient_text=body.patient_text,
                database_url=database_url,
            )
            return draft.model_dump(mode="json")
        except WorkflowError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.post("/api/drafts/{draft_id}/reject")
    def api_reject_draft(draft_id: str, body: RejectBody):
        try:
            draft = reject_draft(draft_id, body.actor, reason=body.reason, database_url=database_url)
            return draft.model_dump(mode="json")
        except WorkflowError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.post("/api/drafts/{draft_id}/send")
    def api_send(draft_id: str, body: SendBody):
        try:
            record = send_to_patient(
                draft_id,
                body.actor,
                delivery_method=body.delivery_method,
                confirm=body.confirm,
                database_url=database_url,
            )
            return record.model_dump(mode="json")
        except WorkflowError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.post("/api/outcomes")
    def api_outcome(body: OutcomeBody):
        import uuid

        outcome = StructuredOutcome(
            outcome_id=str(uuid.uuid4()),
            case_id=body.case_id,
            alert_id=body.alert_id,
            patient_recontacted=body.patient_recontacted,
            recontact_method=body.recontact_method,
            clinical_action_taken=body.clinical_action_taken,
            notes=body.notes,
            recorded_by=body.recorded_by,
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
