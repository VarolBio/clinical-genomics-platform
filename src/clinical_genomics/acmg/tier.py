"""Derive draft ACMG five-tier classification from fired criteria counts."""

from clinical_genomics.acmg.rules import LOF_CONSEQUENCES, SYNONYMOUS_CONSEQUENCES
from clinical_genomics.evidence.models import (
    AcmgClassification,
    AcmgCriterionResult,
    CriterionDirection,
    CriterionStrength,
)


def _count_fired(
    criteria: list[AcmgCriterionResult],
    direction: CriterionDirection,
    strength: CriterionStrength,
) -> int:
    return sum(
        1
        for c in criteria
        if c.fired and c.direction == direction and c.strength == strength
    )


def derive_draft_classification(criteria: list[AcmgCriterionResult]) -> tuple[AcmgClassification | None, str]:
    """Apply simplified Richards 2015 combinatorial rules to fired criteria."""
    fired = [c for c in criteria if c.fired]

    pvs = _count_fired(fired, CriterionDirection.PATHOGENIC, CriterionStrength.VERY_STRONG)
    ps = _count_fired(fired, CriterionDirection.PATHOGENIC, CriterionStrength.STRONG)
    pm = _count_fired(fired, CriterionDirection.PATHOGENIC, CriterionStrength.MODERATE)
    pp = _count_fired(fired, CriterionDirection.PATHOGENIC, CriterionStrength.SUPPORTING)

    ba = _count_fired(fired, CriterionDirection.BENIGN, CriterionStrength.STAND_ALONE)
    bs = _count_fired(fired, CriterionDirection.BENIGN, CriterionStrength.STRONG)
    bp = _count_fired(fired, CriterionDirection.BENIGN, CriterionStrength.SUPPORTING)

    pathogenic_rules = [
        (pvs >= 1 and (ps >= 1 or pm >= 2 or (pm >= 1 and pp >= 1) or pp >= 2), "PVS1 plus supporting pathogenic criteria"),
        (ps >= 2, "two strong pathogenic criteria"),
        (ps >= 1 and pm >= 1, "one strong plus one moderate pathogenic criterion"),
        (ps >= 1 and pp >= 2, "one strong plus two supporting pathogenic criteria"),
        (pm >= 3, "three moderate pathogenic criteria"),
        (pm >= 2 and pp >= 2, "two moderate plus two supporting pathogenic criteria"),
        (pm >= 1 and pp >= 4, "one moderate plus four supporting pathogenic criteria"),
    ]

    likely_pathogenic_rules = [
        (pvs >= 1 and pp >= 1, "PVS1 plus one supporting pathogenic criterion"),
        (ps >= 1 and pp >= 1, "one strong plus one supporting pathogenic criterion"),
        (pm >= 2, "two moderate pathogenic criteria"),
        (pm >= 1 and pp >= 3, "one moderate plus three supporting pathogenic criteria"),
        (pp >= 5, "five supporting pathogenic criteria"),
    ]

    benign_rules = [
        (ba >= 1, "BA1 stand-alone benign criterion"),
        (bs >= 2, "two strong benign criteria"),
    ]

    likely_benign_rules = [
        (bs >= 1 and bp >= 1, "one strong plus one supporting benign criterion"),
        (bp >= 2, "two supporting benign criteria"),
    ]

    for condition, rationale in pathogenic_rules:
        if condition:
            return AcmgClassification.PATHOGENIC, rationale

    for condition, rationale in likely_pathogenic_rules:
        if condition:
            return AcmgClassification.LIKELY_PATHOGENIC, rationale

    for condition, rationale in benign_rules:
        if condition:
            return AcmgClassification.BENIGN, rationale

    for condition, rationale in likely_benign_rules:
        if condition:
            return AcmgClassification.LIKELY_BENIGN, rationale

    if fired:
        return AcmgClassification.VUS, "Insufficient combination of criteria for benign or pathogenic classification"
    return None, "No ACMG criteria fired; unable to derive draft classification"


def is_lof_consequence(terms: list[str]) -> bool:
    return any(t in LOF_CONSEQUENCES for t in terms)


def is_synonymous(terms: list[str]) -> bool:
    return bool(terms) and all(t in SYNONYMOUS_CONSEQUENCES for t in terms)
