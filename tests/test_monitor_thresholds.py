"""Tests for actionability thresholds."""

from clinical_genomics.models import AcmgClassification, GenomeBuild
from clinical_genomics.monitor.models import (
    ChangeDirection,
    ChangeSource,
    ClassificationChange,
    ReclassificationEvent,
)
from clinical_genomics.monitor.thresholds import ActionabilityConfig, assess_actionability


def _event(gene: str, prev: AcmgClassification, curr: AcmgClassification) -> ReclassificationEvent:
    from clinical_genomics.monitor.classification import TIER_ORDER

    prev_rank = TIER_ORDER[prev]
    curr_rank = TIER_ORDER[curr]
    if curr_rank > prev_rank:
        direction = ChangeDirection.TOWARD_PATHOGENIC
    elif curr_rank < prev_rank:
        direction = ChangeDirection.TOWARD_BENIGN
    else:
        direction = ChangeDirection.UNCHANGED
    return ReclassificationEvent(
        vrs_id="ga4gh:VA.test",
        gene_symbol=gene,
        chrom="17",
        pos=1,
        ref="G",
        alt="A",
        changes=[
            ClassificationChange(
                source=ChangeSource.CLINVAR,
                previous_tier=prev,
                current_tier=curr,
                direction=direction,
                summary=f"{prev.value} → {curr.value}",
            )
        ],
    )


def test_vus_to_pathogenic_brca1_alerts():
    event = _event("BRCA1", AcmgClassification.VUS, AcmgClassification.PATHOGENIC)
    should_alert, priority, reason = assess_actionability(event)
    assert should_alert is True
    assert "actionable gene BRCA1" in reason


def test_non_actionable_gene_log_only():
    event = _event("GENE1", AcmgClassification.VUS, AcmgClassification.PATHOGENIC)
    should_alert, priority, reason = assess_actionability(event)
    assert should_alert is False
    assert "logged only" in reason
