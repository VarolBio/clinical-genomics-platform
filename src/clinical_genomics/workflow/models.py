"""Workflow domain models (Phase 6)."""

from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel, Field

from clinical_genomics.communication.models import CommunicationDraft
from clinical_genomics.evidence.models import VariantEvidenceBundle
from clinical_genomics.monitor.models import ClinicianAlert


class WorkflowStage(StrEnum):
    ALERT_PENDING = "alert_pending"
    DRAFT_PENDING = "draft_pending"
    DRAFT_APPROVED = "draft_approved"
    SENT = "sent"
    CLOSED = "closed"


class ReviewQueueItem(BaseModel):
    alert_id: str
    case_id: str | None
    subject_id: str | None
    vrs_id: str
    gene_symbol: str | None
    priority: str
    stage: WorkflowStage
    alert_status: str
    draft_id: str | None = None
    draft_status: str | None = None
    created_at: datetime
    variant_label: str


class CaseWorkflowDetail(BaseModel):
    """Full case view: alert → evidence → draft → audit trail."""

    alert: ClinicianAlert
    stage: WorkflowStage
    baseline_evidence: VariantEvidenceBundle | None = None
    current_evidence: VariantEvidenceBundle | None = None
    draft: CommunicationDraft | None = None
    audit_trail: list["AuditEvent"] = Field(default_factory=list)


class AuditEvent(BaseModel):
    event_id: int | None = None
    action: str
    actor: str | None = None
    alert_id: str | None = None
    draft_id: str | None = None
    case_id: str | None = None
    detail: dict | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class PatientSendRecord(BaseModel):
    send_id: str
    draft_id: str
    alert_id: str
    case_id: str | None
    subject_id: str | None
    sent_by: str
    delivery_method: str
    patient_message: str
    sent_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    external_reference: str | None = None


class StructuredOutcome(BaseModel):
    outcome_id: str
    case_id: str
    alert_id: str
    patient_recontacted: bool
    recontact_method: str | None = None
    clinical_action_taken: str | None = None
    notes: str | None = None
    recorded_by: str
    recorded_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
