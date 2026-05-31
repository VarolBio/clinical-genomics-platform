"""Tests for evidence diff engine."""

from clinical_genomics.evidence.models import ClinVarAnnotation, ClinVarAssertion
from clinical_genomics.models import AcmgClassification, GenomeBuild
from clinical_genomics.evidence.models import VariantEvidenceBundle
from clinical_genomics.monitor.diff import diff_evidence, has_meaningful_change
from clinical_genomics.monitor.models import ChangeSource
from clinical_genomics.monitor.replay import make_bundle_with_clinvar


def _template() -> VariantEvidenceBundle:
    return VariantEvidenceBundle(
        vrs_id="ga4gh:VA.test",
        chrom="17",
        pos=1,
        ref="G",
        alt="A",
        genome_build=GenomeBuild.GRCH38,
    )


def test_clinvar_tier_change_detected():
    baseline = make_bundle_with_clinvar(_template(), "Uncertain significance")
    current = make_bundle_with_clinvar(_template(), "Pathogenic")
    changes = diff_evidence(baseline, current)
    assert has_meaningful_change(changes)
    assert changes[0].source == ChangeSource.CLINVAR
    assert changes[0].previous_tier == AcmgClassification.VUS
    assert changes[0].current_tier == AcmgClassification.PATHOGENIC


def test_no_change_when_clinvar_identical():
    baseline = make_bundle_with_clinvar(_template(), "Pathogenic")
    current = make_bundle_with_clinvar(_template(), "Pathogenic")
    changes = diff_evidence(baseline, current)
    assert not has_meaningful_change(changes)
