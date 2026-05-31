"""Generate draft clinician alerts from reclassification events."""

from __future__ import annotations

import uuid

from clinical_genomics.monitor.models import (
    AlertPriority,
    ClinicianAlert,
    ReclassificationEvent,
)


def _variant_label(event: ReclassificationEvent) -> str:
    gene = f" ({event.gene_symbol})" if event.gene_symbol else ""
    return f"{event.chrom}:{event.pos} {event.ref}>{event.alt}{gene}"


def build_clinician_alert(
    event: ReclassificationEvent,
    priority: AlertPriority,
    actionability_reason: str,
) -> ClinicianAlert:
    """Draft a clinician-facing summary — requires explicit review before any action."""
    lines = [
        f"Evidence change detected for variant {_variant_label(event)}.",
        "",
        "Summary of changes:",
    ]
    for change in event.changes:
        lines.append(f"  • [{change.source.value}] {change.summary}")
        if change.newly_fired_criteria:
            lines.append(f"    New criteria: {', '.join(change.newly_fired_criteria)}")
        if change.current_assertions:
            lines.append(f"    Current ClinVar: {', '.join(change.current_assertions[:5])}")

    if event.case_id or event.subject_id:
        lines.extend(
            [
                "",
                f"Affected case: {event.case_id or 'n/a'} / subject: {event.subject_id or 'n/a'}",
            ]
        )

    lines.extend(
        [
            "",
            f"Actionability: {actionability_reason}",
            "",
            "Recommended next step: Review updated ClinVar/ClinGen evidence and determine "
            "whether patient recontact is warranted. This system does not recommend recontact.",
        ]
    )

    return ClinicianAlert(
        alert_id=str(uuid.uuid4()),
        event=event,
        priority=priority,
        actionability_reason=actionability_reason,
        clinician_summary="\n".join(lines),
    )
