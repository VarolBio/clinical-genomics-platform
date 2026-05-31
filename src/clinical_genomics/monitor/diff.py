"""Diff stored vs current evidence snapshots."""

from __future__ import annotations

from clinical_genomics.evidence.models import VariantEvidenceBundle
from clinical_genomics.monitor.classification import (
    extract_monitoring_tiers,
    tier_delta,
)
from clinical_genomics.monitor.models import ChangeDirection, ChangeSource, ClassificationChange


def _clinsig_list(bundle: VariantEvidenceBundle) -> list[str]:
    if bundle.clinvar is None:
        return []
    return [
        a.clinical_significance
        for a in bundle.clinvar.assertions
        if a.clinical_significance
    ]


def _fired_criteria(bundle: VariantEvidenceBundle) -> set[str]:
    if bundle.acmg is None:
        return set()
    return {c.code for c in bundle.acmg.criteria if c.fired}


def _direction(previous, current) -> ChangeDirection:  # noqa: ANN001
    delta = tier_delta(previous, current)
    if delta is None:
        return ChangeDirection.UNKNOWN
    if delta > 0:
        return ChangeDirection.TOWARD_PATHOGENIC
    if delta < 0:
        return ChangeDirection.TOWARD_BENIGN
    return ChangeDirection.UNCHANGED


def diff_evidence(
    baseline: VariantEvidenceBundle,
    current: VariantEvidenceBundle,
) -> list[ClassificationChange]:
    """Compare two evidence bundles and return detected changes."""
    changes: list[ClassificationChange] = []

    base_tiers = extract_monitoring_tiers(baseline)
    curr_tiers = extract_monitoring_tiers(current)

    # ClinVar tier change
    prev_cv = base_tiers["clinvar"]
    curr_cv = curr_tiers["clinvar"]
    if prev_cv != curr_cv and (prev_cv is not None or curr_cv is not None):
        direction = _direction(prev_cv, curr_cv)
        if direction != ChangeDirection.UNCHANGED:
            prev_label = prev_cv.value if prev_cv else "none"
            curr_label = curr_cv.value if curr_cv else "none"
            changes.append(
                ClassificationChange(
                    source=ChangeSource.CLINVAR,
                    previous_tier=prev_cv,
                    current_tier=curr_cv,
                    direction=direction,
                    summary=f"ClinVar classification changed: {prev_label} → {curr_label}",
                    previous_assertions=_clinsig_list(baseline),
                    current_assertions=_clinsig_list(current),
                )
            )

    # Draft ACMG tier change (informational — not asserted as clinical truth)
    prev_acmg = base_tiers["draft_acmg"]
    curr_acmg = curr_tiers["draft_acmg"]
    if prev_acmg != curr_acmg and (prev_acmg is not None or curr_acmg is not None):
        direction = _direction(prev_acmg, curr_acmg)
        if direction != ChangeDirection.UNCHANGED:
            prev_label = prev_acmg.value if prev_acmg else "none"
            curr_label = curr_acmg.value if curr_acmg else "none"
            base_fired = _fired_criteria(baseline)
            curr_fired = _fired_criteria(current)
            changes.append(
                ClassificationChange(
                    source=ChangeSource.DRAFT_ACMG,
                    previous_tier=prev_acmg,
                    current_tier=curr_acmg,
                    direction=direction,
                    summary=f"Draft ACMG tier changed: {prev_label} → {curr_label}",
                    newly_fired_criteria=sorted(curr_fired - base_fired),
                    resolved_criteria=sorted(base_fired - curr_fired),
                )
            )

    # Newly fired criteria without tier change (silent at alert layer unless configured)
    if not any(c.source == ChangeSource.DRAFT_ACMG for c in changes):
        base_fired = _fired_criteria(baseline)
        curr_fired = _fired_criteria(current)
        new_criteria = curr_fired - base_fired
        resolved = base_fired - curr_fired
        if new_criteria or resolved:
            changes.append(
                ClassificationChange(
                    source=ChangeSource.CRITERIA,
                    previous_tier=prev_acmg,
                    current_tier=curr_acmg,
                    direction=ChangeDirection.UNKNOWN,
                    summary="ACMG criteria evidence updated",
                    newly_fired_criteria=sorted(new_criteria),
                    resolved_criteria=sorted(resolved),
                )
            )

    return changes


def has_meaningful_change(changes: list[ClassificationChange]) -> bool:
    """True if any change is not purely criteria-only with no tier movement."""
    for change in changes:
        if change.source == ChangeSource.CRITERIA:
            continue
        if change.direction not in {ChangeDirection.UNCHANGED, ChangeDirection.UNKNOWN}:
            return True
        if change.previous_tier != change.current_tier:
            return True
    return any(c.newly_fired_criteria or c.resolved_criteria for c in changes)
