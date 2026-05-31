"""Tests for communication draft generation."""

from pathlib import Path

from clinical_genomics.communication.generator import generate_communication_draft
from clinical_genomics.communication.guardrails import validate_draft
from clinical_genomics.communication.rag_context import build_rag_context
from clinical_genomics.evidence.models import TranscriptConsequence, VariantEvidenceBundle, VepAnnotation
from clinical_genomics.models import AcmgClassification, GenomeBuild
from clinical_genomics.monitor.models import (
    AlertPriority,
    ChangeDirection,
    ChangeSource,
    ClassificationChange,
    ClinicianAlert,
    ReclassificationEvent,
)
from clinical_genomics.monitor.replay import make_bundle_with_clinvar

FIXTURES = Path(__file__).parent / "fixtures"


def _sample_alert() -> ClinicianAlert:
    event = ReclassificationEvent(
        vrs_id="ga4gh:VA.test",
        case_id="case-1",
        subject_id="subj-1",
        gene_symbol="BRCA1",
        chrom="17",
        pos=43094464,
        ref="G",
        alt="A",
        changes=[
            ClassificationChange(
                source=ChangeSource.CLINVAR,
                previous_tier=AcmgClassification.VUS,
                current_tier=AcmgClassification.PATHOGENIC,
                direction=ChangeDirection.TOWARD_PATHOGENIC,
                summary="ClinVar classification changed: Uncertain significance → Pathogenic",
                previous_assertions=["Uncertain significance"],
                current_assertions=["Pathogenic"],
            )
        ],
    )
    return ClinicianAlert(
        alert_id="alert-test-001",
        event=event,
        priority=AlertPriority.HIGH,
        actionability_reason="ClinVar moved toward pathogenic in actionable gene BRCA1",
        clinician_summary="Test alert summary",
    )


def _sample_evidence(significance: str) -> VariantEvidenceBundle:
    template = VariantEvidenceBundle(
        vrs_id="ga4gh:VA.test",
        chrom="17",
        pos=43094464,
        ref="G",
        alt="A",
        genome_build=GenomeBuild.GRCH38,
        vep=VepAnnotation(
            transcripts=[TranscriptConsequence(gene_symbol="BRCA1", consequence_terms=["missense_variant"])]
        ),
    )
    return make_bundle_with_clinvar(template, significance)


def test_generate_draft_passes_guardrails():
    alert = _sample_alert()
    baseline = _sample_evidence("Uncertain significance")
    current = _sample_evidence("Pathogenic")
    draft = generate_communication_draft(alert, baseline=baseline, current=current, provider="template")

    assert draft.guardrail_passed is True
    assert "DRAFT" in draft.clinician_draft
    assert "DRAFT" in draft.patient_draft
    assert "reclassified" not in draft.clinician_draft.lower()
    assert draft.citations
    assert draft.rag_context_hash


def test_forbidden_phrase_fails_guardrail():
    context = build_rag_context(_sample_alert())
    result = validate_draft(
        "DRAFT — For clinician review only. The variant was reclassified to pathogenic.",
        audience="clinician",
        allowed_facts=context,
    )
    assert result.passed is False
    assert any("Forbidden" in e for e in result.errors)
