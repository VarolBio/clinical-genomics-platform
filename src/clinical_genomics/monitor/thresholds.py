"""Actionability thresholds — co-configurable with clinical advisor."""

from __future__ import annotations

from dataclasses import dataclass, field

from clinical_genomics.models import AcmgClassification
from clinical_genomics.monitor.classification import TIER_ORDER
from clinical_genomics.monitor.models import (
    AlertPriority,
    ChangeDirection,
    ChangeSource,
    ClassificationChange,
    ReclassificationEvent,
)

# Hereditary-cancer beachhead: genes where tier changes are clinically actionable.
DEFAULT_ACTIONABLE_GENES = frozenset(
    {
        "BRCA1",
        "BRCA2",
        "TP53",
        "PTEN",
        "PALB2",
        "ATM",
        "CHEK2",
        "MLH1",
        "MSH2",
        "MSH6",
        "PMS2",
        "EPCAM",
    }
)


@dataclass
class ActionabilityConfig:
    """Defines which classification transitions warrant clinician alerts."""

    actionable_genes: frozenset[str] = DEFAULT_ACTIONABLE_GENES
    # Alert when ClinVar tier crosses these boundaries in actionable genes.
    alert_toward_pathogenic_from_max: AcmgClassification = AcmgClassification.VUS
    alert_toward_benign_from_min: AcmgClassification = AcmgClassification.LIKELY_PATHOGENIC
    alert_on_any_pathogenic_in_actionable_gene: bool = True
    alert_on_draft_acmg_change: bool = False  # ClinVar is source of truth for monitor wedge
    log_criteria_only_changes: bool = True


DEFAULT_ACTIONABILITY = ActionabilityConfig()


def assess_actionability(
    event: ReclassificationEvent,
    config: ActionabilityConfig | None = None,
) -> tuple[bool, AlertPriority, str]:
    """Return (should_alert, priority, reason) for a reclassification event."""
    cfg = config or DEFAULT_ACTIONABILITY
    gene = (event.gene_symbol or "").upper()
    in_actionable_gene = gene in cfg.actionable_genes

    for change in event.changes:
        if change.source == ChangeSource.CRITERIA and cfg.log_criteria_only_changes:
            continue
        if change.source == ChangeSource.DRAFT_ACMG and not cfg.alert_on_draft_acmg_change:
            continue

        if change.source != ChangeSource.CLINVAR:
            continue

        if change.direction == ChangeDirection.TOWARD_PATHOGENIC:
            prev = change.previous_tier
            curr = change.current_tier
            if curr is None:
                continue
            prev_rank = TIER_ORDER.get(prev, -1) if prev else -1
            curr_rank = TIER_ORDER[curr]
            threshold_rank = TIER_ORDER[cfg.alert_toward_pathogenic_from_max]

            if in_actionable_gene and curr_rank >= TIER_ORDER[AcmgClassification.LIKELY_PATHOGENIC]:
                if prev_rank <= threshold_rank:
                    priority = (
                        AlertPriority.HIGH
                        if curr == AcmgClassification.PATHOGENIC
                        else AlertPriority.MEDIUM
                    )
                    return (
                        True,
                        priority,
                        f"ClinVar moved toward pathogenic ({change.summary}) in actionable gene {gene}",
                    )
            if cfg.alert_on_any_pathogenic_in_actionable_gene and in_actionable_gene:
                if curr in {AcmgClassification.PATHOGENIC, AcmgClassification.LIKELY_PATHOGENIC}:
                    if prev != curr:
                        return (
                            True,
                            AlertPriority.MEDIUM,
                            f"ClinVar significance updated in actionable gene {gene}",
                        )

        if change.direction == ChangeDirection.TOWARD_BENIGN:
            prev = change.previous_tier
            curr = change.current_tier
            if prev is None or curr is None:
                continue
            prev_rank = TIER_ORDER[prev]
            curr_rank = TIER_ORDER[curr]
            threshold_rank = TIER_ORDER[cfg.alert_toward_benign_from_min]
            if in_actionable_gene and prev_rank >= threshold_rank and curr_rank <= TIER_ORDER[AcmgClassification.VUS]:
                return (
                    True,
                    AlertPriority.MEDIUM,
                    f"ClinVar moved toward benign ({change.summary}) — may affect prior clinical management",
                )

    if event.changes and not in_actionable_gene:
        return (
            False,
            AlertPriority.LOG_ONLY,
            f"Change detected in non-actionable gene {gene or 'unknown'} — logged only",
        )

    return False, AlertPriority.LOG_ONLY, "No actionability threshold met — logged only"
