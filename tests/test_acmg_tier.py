"""Tests for draft tier derivation."""

from clinical_genomics.acmg.tier import derive_draft_classification
from clinical_genomics.evidence.models import (
    AcmgCriterionResult,
    CriterionDirection,
    CriterionStrength,
)
from clinical_genomics.models import AcmgClassification


def _criterion(code: str, direction: CriterionDirection, strength: CriterionStrength, fired: bool):
    return AcmgCriterionResult(
        code=code,
        direction=direction,
        strength=strength,
        fired=fired,
        rationale="test",
    )


def test_ba1_alone_is_benign():
    tier, _ = derive_draft_classification(
        [_criterion("BA1", CriterionDirection.BENIGN, CriterionStrength.STAND_ALONE, True)]
    )
    assert tier == AcmgClassification.BENIGN


def test_insufficient_criteria_is_vus():
    tier, rationale = derive_draft_classification(
        [_criterion("PM2", CriterionDirection.PATHOGENIC, CriterionStrength.MODERATE, True)]
    )
    assert tier == AcmgClassification.VUS
    assert "Insufficient" in rationale
