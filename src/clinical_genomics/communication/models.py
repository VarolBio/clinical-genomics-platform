"""Communication draft models (Phase 5)."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class DraftStatus(StrEnum):
    DRAFT = "draft"
    PENDING_REVIEW = "pending_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    SENT = "sent"


class EvidenceCitation(BaseModel):
    """Pointer to a fact in the supplied evidence context."""

    source: str = Field(description="e.g. ClinVar, gnomAD, ACMG")
    fact: str


class CommunicationDraft(BaseModel):
    """Clinician + patient drafts generated from RAG context only."""

    draft_id: str
    alert_id: str
    clinician_draft: str
    patient_draft: str
    citations: list[EvidenceCitation] = Field(default_factory=list)
    rag_context_hash: str = Field(description="SHA256 of evidence context for audit")
    status: DraftStatus = DraftStatus.PENDING_REVIEW
    guardrail_passed: bool = False
    guardrail_warnings: list[str] = Field(default_factory=list)
    llm_provider: str = "template"
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    reviewed_at: datetime | None = None
    reviewed_by: str | None = None
    edited_clinician_draft: str | None = None
    edited_patient_draft: str | None = None
    disclaimer: str = (
        "DRAFT — Not for patient use until reviewed and approved by a licensed "
        "genetic counselor or clinician. This text describes an evidence change; "
        "it is not a clinical reclassification."
    )


class GuardrailResult(BaseModel):
    passed: bool
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class EvalRating(StrEnum):
    APPROVE_NO_EDITS = "approve_no_edits"
    APPROVE_MINOR_EDITS = "approve_minor_edits"
    NEEDS_MAJOR_EDITS = "needs_major_edits"
    UNSAFE = "unsafe"


class DraftEvaluation(BaseModel):
    """Clinical advisor rating for draft quality (Phase 5 eval harness)."""

    eval_id: str
    draft_id: str
    reviewer: str
    rating: EvalRating
    notes: str | None = None
    unsupported_claims: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class EvalMetrics(BaseModel):
    total: int = 0
    approve_no_edits: int = 0
    approve_minor_edits: int = 0
    needs_major_edits: int = 0
    unsafe: int = 0
    approval_rate: float = 0.0
    unsupported_claim_rate: float = 0.0

    def compute(self) -> EvalMetrics:
        if self.total == 0:
            return self
        approved = self.approve_no_edits + self.approve_minor_edits
        self.approval_rate = approved / self.total
        return self
