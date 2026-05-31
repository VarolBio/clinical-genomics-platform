"""Generate clinician and patient communication drafts from alerts."""

from __future__ import annotations

import json
import uuid

from clinical_genomics.communication.guardrails import validate_draft
from clinical_genomics.communication.llm import LLMClient, get_llm_client
from clinical_genomics.communication.models import CommunicationDraft, DraftStatus, EvidenceCitation
from clinical_genomics.communication.prompts import (
    CLINICIAN_SYSTEM,
    CLINICIAN_USER,
    PATIENT_SYSTEM,
    PATIENT_USER,
)
from clinical_genomics.communication.rag_context import build_rag_context, context_hash
from clinical_genomics.evidence.models import VariantEvidenceBundle
from clinical_genomics.monitor.models import ClinicianAlert


def generate_communication_draft(
    alert: ClinicianAlert,
    *,
    baseline: VariantEvidenceBundle | None = None,
    current: VariantEvidenceBundle | None = None,
    llm: LLMClient | None = None,
    provider: str = "auto",
) -> CommunicationDraft:
    """RAG drafting: LLM writes only from supplied evidence context."""
    client = llm or get_llm_client(provider)
    context = build_rag_context(alert, baseline=baseline, current=current)
    ctx_json = json.dumps(context, indent=2, default=str)
    ctx_hash = context_hash(context)

    clinician_text = client.complete(CLINICIAN_SYSTEM, CLINICIAN_USER.format(context_json=ctx_json))
    patient_text = client.complete(PATIENT_SYSTEM, PATIENT_USER.format(context_json=ctx_json))

    clinician_result = validate_draft(clinician_text, audience="clinician", allowed_facts=context)
    patient_result = validate_draft(patient_text, audience="patient", allowed_facts=context)

    all_errors = clinician_result.errors + patient_result.errors
    all_warnings = clinician_result.warnings + patient_result.warnings
    passed = clinician_result.passed and patient_result.passed

    citations = _extract_citations(context)

    return CommunicationDraft(
        draft_id=str(uuid.uuid4()),
        alert_id=alert.alert_id,
        clinician_draft=clinician_text,
        patient_draft=patient_text,
        citations=citations,
        rag_context_hash=ctx_hash,
        status=DraftStatus.PENDING_REVIEW if passed else DraftStatus.DRAFT,
        guardrail_passed=passed,
        guardrail_warnings=all_errors + all_warnings,
        llm_provider=client.provider_name,
    )


def _extract_citations(context: dict) -> list[EvidenceCitation]:
    citations: list[EvidenceCitation] = []
    for change in context.get("detected_changes", []):
        citations.append(
            EvidenceCitation(source=change.get("source", "change"), fact=change.get("summary", ""))
        )
    current = (context.get("evidence") or {}).get("current") or {}
    for sig in current.get("clinvar") or []:
        if sig.get("significance"):
            citations.append(EvidenceCitation(source="ClinVar", fact=sig["significance"]))
    if current.get("gnomad"):
        af = current["gnomad"].get("allele_frequency")
        if af is not None:
            citations.append(EvidenceCitation(source="gnomAD", fact=f"AF={af}"))
    return citations
