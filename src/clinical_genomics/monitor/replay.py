"""Retrospective ClinVar replay for monitor validation (Phase 7 prep)."""

from __future__ import annotations

from dataclasses import dataclass

from clinical_genomics.evidence.models import ClinVarAnnotation, ClinVarAssertion, VariantEvidenceBundle
from clinical_genomics.evidence.provenance import historical_replay_provenance, synthetic_provenance
from clinical_genomics.monitor.classification import normalize_clinsig
from clinical_genomics.monitor.models import ReplayResult, ReclassificationEvent
from clinical_genomics.monitor.runner import TrackedVariant, check_variant
from clinical_genomics.monitor.thresholds import ActionabilityConfig, assess_actionability


@dataclass(frozen=True)
class ReplayCase:
    """One historical reclassification scenario."""

    name: str
    baseline: VariantEvidenceBundle
    current: VariantEvidenceBundle
    gene_symbol: str | None = None
    case_id: str = "replay-case"
    subject_id: str = "replay-subject"
    expected_alert: bool = True


def replay_cases(
    cases: list[ReplayCase],
    actionability: ActionabilityConfig | None = None,
) -> ReplayResult:
    """Replay historical ClinVar transitions and measure alert sensitivity."""
    result = ReplayResult()
    cfg = actionability or ActionabilityConfig()

    for case in cases:
        result.total_cases += 1
        from clinical_genomics.models import GenomeBuild, VariantRecord

        variant = VariantRecord(
            vrs_id=case.baseline.vrs_id,
            chrom=case.baseline.chrom,
            pos=case.baseline.pos,
            ref=case.baseline.ref,
            alt=case.baseline.alt,
            genome_build=case.baseline.genome_build,
            gene_symbol=case.gene_symbol,
        )
        tracked = TrackedVariant(
            variant=variant,
            case_id=case.case_id,
            subject_id=case.subject_id,
            baseline=case.baseline,
        )
        event, alert = check_variant(tracked, case.current, actionability=cfg)
        alerted = alert is not None

        detail = {
            "name": case.name,
            "expected_alert": case.expected_alert,
            "alerted": alerted,
            "changes": [c.summary for c in event.changes] if event else [],
        }
        result.details.append(detail)

        if event:
            result.events.append(event)

        if case.expected_alert and alerted:
            result.true_positives += 1
        elif case.expected_alert and not alerted:
            result.false_negatives += 1
        elif not case.expected_alert and alerted:
            result.false_positives += 1

    return result


def make_bundle_with_clinvar(
    template: VariantEvidenceBundle,
    significance: str,
    *,
    rcv: str = "RCV000000001",
    provenance_note: str | None = None,
) -> VariantEvidenceBundle:
    """Helper to build a snapshot with a specific ClinVar classification."""
    bundle = template.model_copy(
        update={
            "clinvar": ClinVarAnnotation(
                assertions=[
                    ClinVarAssertion(
                        rcv_accession=rcv,
                        clinical_significance=significance,
                        review_status="criteria provided, single submitter",
                    )
                ]
            )
        }
    )
    if provenance_note:
        bundle.provenance = historical_replay_provenance(note=provenance_note)
    else:
        bundle.provenance = synthetic_provenance(note="Synthetic ClinVar assertion for unit tests / replay")
    return bundle


def builtin_replay_cases() -> list[ReplayCase]:
    """Standard retrospective scenarios for hereditary-cancer monitor validation."""
    from clinical_genomics.evidence.models import TranscriptConsequence, VepAnnotation
    from clinical_genomics.models import GenomeBuild

    template = VariantEvidenceBundle(
        vrs_id="ga4gh:VA.replay-brca1",
        chrom="17",
        pos=43094464,
        ref="G",
        alt="A",
        genome_build=GenomeBuild.GRCH38,
        vep=VepAnnotation(
            transcripts=[
                TranscriptConsequence(
                    gene_symbol="BRCA1",
                    consequence_terms=["missense_variant"],
                    canonical=True,
                )
            ]
        ),
    )

    return [
        ReplayCase(
            name="BRCA1 VUS→Pathogenic",
            baseline=make_bundle_with_clinvar(template, "Uncertain significance"),
            current=make_bundle_with_clinvar(template, "Pathogenic"),
            gene_symbol="BRCA1",
            expected_alert=True,
        ),
        ReplayCase(
            name="BRCA1 VUS→Likely pathogenic",
            baseline=make_bundle_with_clinvar(template, "Uncertain significance"),
            current=make_bundle_with_clinvar(template, "Likely pathogenic"),
            gene_symbol="BRCA1",
            expected_alert=True,
        ),
        ReplayCase(
            name="BRCA1 Pathogenic→Pathogenic (no change)",
            baseline=make_bundle_with_clinvar(template, "Pathogenic"),
            current=make_bundle_with_clinvar(template, "Pathogenic"),
            gene_symbol="BRCA1",
            expected_alert=False,
        ),
        ReplayCase(
            name="Non-actionable gene VUS→Pathogenic",
            baseline=make_bundle_with_clinvar(template, "Uncertain significance"),
            current=make_bundle_with_clinvar(template, "Pathogenic"),
            gene_symbol="GENE1",
            expected_alert=False,
        ),
    ]


def run_builtin_replay(actionability: ActionabilityConfig | None = None) -> ReplayResult:
    return replay_cases(builtin_replay_cases(), actionability=actionability)


def would_alert_for_transition(
    gene: str,
    previous_sig: str,
    current_sig: str,
    actionability: ActionabilityConfig | None = None,
) -> bool:
    """Quick check whether a ClinVar transition would trigger an alert."""
    prev_tier = normalize_clinsig(previous_sig)
    curr_tier = normalize_clinsig(current_sig)
    if prev_tier is None or curr_tier is None:
        return False

    from clinical_genomics.monitor.models import (
        ChangeDirection,
        ChangeSource,
        ClassificationChange,
        ReclassificationEvent,
    )

    direction = ChangeDirection.UNCHANGED
    from clinical_genomics.monitor.classification import tier_delta

    delta = tier_delta(prev_tier, curr_tier)
    if delta is not None:
        if delta > 0:
            direction = ChangeDirection.TOWARD_PATHOGENIC
        elif delta < 0:
            direction = ChangeDirection.TOWARD_BENIGN

    event = ReclassificationEvent(
        vrs_id="ga4gh:VA.replay",
        gene_symbol=gene,
        chrom="17",
        pos=1,
        ref="G",
        alt="A",
        changes=[
            ClassificationChange(
                source=ChangeSource.CLINVAR,
                previous_tier=prev_tier,
                current_tier=curr_tier,
                direction=direction,
                summary=f"{previous_sig} → {current_sig}",
            )
        ],
    )
    should_alert, _, _ = assess_actionability(event, actionability)
    return should_alert
