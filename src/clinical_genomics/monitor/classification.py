"""Normalize ClinVar / ACMG strings to canonical five-tier classifications."""

from __future__ import annotations

from clinical_genomics.evidence.models import ClinVarAnnotation, VariantEvidenceBundle
from clinical_genomics.models import AcmgClassification

# Ordered from benign to pathogenic for transition detection.
TIER_ORDER: dict[AcmgClassification, int] = {
    AcmgClassification.BENIGN: 0,
    AcmgClassification.LIKELY_BENIGN: 1,
    AcmgClassification.VUS: 2,
    AcmgClassification.LIKELY_PATHOGENIC: 3,
    AcmgClassification.PATHOGENIC: 4,
}

_CLINSIG_MAP: list[tuple[frozenset[str], AcmgClassification]] = [
    (frozenset({"pathogenic", "pathogenic/likely pathogenic"}), AcmgClassification.PATHOGENIC),
    (frozenset({"likely pathogenic", "likely_pathogenic"}), AcmgClassification.LIKELY_PATHOGENIC),
    (
        frozenset({"uncertain significance", "uncertain_significance", "vus", "not provided"}),
        AcmgClassification.VUS,
    ),
    (frozenset({"likely benign", "likely_benign"}), AcmgClassification.LIKELY_BENIGN),
    (frozenset({"benign", "benign/likely benign"}), AcmgClassification.BENIGN),
]


def normalize_clinsig(value: str | None) -> AcmgClassification | None:
    """Map a ClinVar clinical significance string to a five-tier classification."""
    if not value:
        return None
    normalized = value.lower().replace("_", " ").strip()
    if "conflicting" in normalized:
        return None
    if "pathogenic" in normalized and "likely" not in normalized and "benign" not in normalized:
        return AcmgClassification.PATHOGENIC
    if "likely pathogenic" in normalized:
        return AcmgClassification.LIKELY_PATHOGENIC
    if "likely benign" in normalized:
        return AcmgClassification.LIKELY_BENIGN
    if "benign" in normalized and "pathogenic" not in normalized:
        return AcmgClassification.BENIGN
    if "uncertain" in normalized or normalized == "vus":
        return AcmgClassification.VUS
    for keywords, tier in _CLINSIG_MAP:
        if normalized in keywords:
            return tier
    return None


def primary_clinvar_tier(clinvar: ClinVarAnnotation | None) -> AcmgClassification | None:
    """Pick the most pathogenic ClinVar assertion as the representative tier."""
    if clinvar is None or not clinvar.assertions:
        return None
    tiers: list[AcmgClassification] = []
    for assertion in clinvar.assertions:
        tier = normalize_clinsig(assertion.clinical_significance)
        if tier is not None:
            tiers.append(tier)
    if not tiers:
        return None
    return max(tiers, key=lambda t: TIER_ORDER[t])


def extract_monitoring_tiers(bundle: VariantEvidenceBundle) -> dict[str, AcmgClassification | None]:
    """Extract comparable tiers from an evidence bundle."""
    return {
        "clinvar": primary_clinvar_tier(bundle.clinvar),
        "draft_acmg": bundle.acmg.draft_classification if bundle.acmg else None,
    }


def tier_delta(
    previous: AcmgClassification | None,
    current: AcmgClassification | None,
) -> int | None:
    """Return tier index delta (positive = toward pathogenic). None if either tier missing."""
    if previous is None or current is None:
        return None
    return TIER_ORDER[current] - TIER_ORDER[previous]
