"""Monitor domain models."""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from clinical_genomics.evidence.models import VariantEvidenceBundle
from clinical_genomics.models import AcmgClassification


class ChangeSource(StrEnum):
    CLINVAR = "ClinVar"
    DRAFT_ACMG = "draft_acmg"
    CRITERIA = "criteria"


class ChangeDirection(StrEnum):
    TOWARD_PATHOGENIC = "toward_pathogenic"
    TOWARD_BENIGN = "toward_benign"
    UNCHANGED = "unchanged"
    UNKNOWN = "unknown"


class ClassificationChange(BaseModel):
    """Detected change between two evidence snapshots."""

    source: ChangeSource
    previous_tier: AcmgClassification | None
    current_tier: AcmgClassification | None
    direction: ChangeDirection
    summary: str
    previous_assertions: list[str] = Field(default_factory=list)
    current_assertions: list[str] = Field(default_factory=list)
    newly_fired_criteria: list[str] = Field(default_factory=list)
    resolved_criteria: list[str] = Field(default_factory=list)


class AlertPriority(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    LOG_ONLY = "log_only"


class AlertStatus(StrEnum):
    PENDING_REVIEW = "pending_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    SENT = "sent"


class ReclassificationEvent(BaseModel):
    """A clinically meaningful classification change for one variant."""

    vrs_id: str
    case_id: str | None = None
    subject_id: str | None = None
    gene_symbol: str | None = None
    chrom: str
    pos: int
    ref: str
    alt: str
    changes: list[ClassificationChange] = Field(default_factory=list)
    detected_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    baseline_snapshot_at: datetime | None = None
    current_snapshot_at: datetime | None = None


class ClinicianAlert(BaseModel):
    """Draft alert for clinician review — not patient-facing, not auto-sent."""

    alert_id: str
    event: ReclassificationEvent
    priority: AlertPriority
    actionability_reason: str
    clinician_summary: str
    status: AlertStatus = AlertStatus.PENDING_REVIEW
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    disclaimer: str = (
        "Change detected in external evidence — not a clinical reclassification. "
        "A licensed genetic counselor or clinician must review, edit, and approve before any action."
    )


class MonitorRunResult(BaseModel):
    """Summary of one monitor pass over the registry."""

    run_id: str
    started_at: datetime
    completed_at: datetime | None = None
    variants_checked: int = 0
    changes_detected: int = 0
    alerts_created: int = 0
    log_only: int = 0
    errors: list[str] = Field(default_factory=list)
    events: list[ReclassificationEvent] = Field(default_factory=list)
    alerts: list[ClinicianAlert] = Field(default_factory=list)


class ReplayResult(BaseModel):
    """Retrospective replay outcome for validation (Phase 7)."""

    total_cases: int = 0
    true_positives: int = 0
    false_positives: int = 0
    false_negatives: int = 0
    events: list[ReclassificationEvent] = Field(default_factory=list)
    details: list[dict[str, Any]] = Field(default_factory=list)
