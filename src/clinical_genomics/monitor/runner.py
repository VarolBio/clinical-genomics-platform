"""Monitor runner — re-check registry variants against current evidence."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

import httpx

from clinical_genomics.evidence.annotator import annotate_variant
from clinical_genomics.evidence.models import VariantEvidenceBundle
from clinical_genomics.ingestion.canonical import MonitoringStatus
from clinical_genomics.models import GenomeBuild, VariantRecord
from clinical_genomics.monitor.alerts import build_clinician_alert
from clinical_genomics.monitor.diff import diff_evidence, has_meaningful_change
from clinical_genomics.monitor.models import (
    AlertPriority,
    ClinicianAlert,
    MonitorRunResult,
    ReclassificationEvent,
)
from clinical_genomics.monitor.thresholds import ActionabilityConfig, assess_actionability
from clinical_genomics.registry.db import (
    get_baseline_evidence,
    list_tracked_variants,
    save_alert,
    save_evidence_snapshot,
    save_monitor_run,
)


@dataclass(frozen=True)
class TrackedVariant:
    variant: VariantRecord
    case_id: str | None
    subject_id: str | None
    baseline: VariantEvidenceBundle


def _gene_from_bundle(bundle: VariantEvidenceBundle) -> str | None:
    if bundle.vep and bundle.vep.transcripts:
        for tx in bundle.vep.transcripts:
            if tx.gene_symbol:
                return tx.gene_symbol
    return None


def check_variant(
    tracked: TrackedVariant,
    current: VariantEvidenceBundle,
    *,
    actionability: ActionabilityConfig | None = None,
) -> tuple[ReclassificationEvent | None, ClinicianAlert | None]:
    """Diff baseline vs current evidence and apply actionability thresholds."""
    changes = diff_evidence(tracked.baseline, current)
    if not has_meaningful_change(changes):
        return None, None

    gene = tracked.variant.gene_symbol or _gene_from_bundle(current) or _gene_from_bundle(tracked.baseline)
    event = ReclassificationEvent(
        vrs_id=tracked.variant.vrs_id,
        case_id=tracked.case_id,
        subject_id=tracked.subject_id,
        gene_symbol=gene,
        chrom=tracked.variant.chrom,
        pos=tracked.variant.pos,
        ref=tracked.variant.ref,
        alt=tracked.variant.alt,
        changes=changes,
        baseline_snapshot_at=tracked.baseline.annotated_at,
        current_snapshot_at=current.annotated_at,
    )

    should_alert, priority, reason = assess_actionability(event, actionability)
    if not should_alert:
        return event, None

    alert = build_clinician_alert(event, priority, reason)
    return event, alert


def run_monitor(
    tracked_variants: list[TrackedVariant] | None = None,
    *,
    database_url: str | None = None,
    client: httpx.Client | None = None,
    skip_remote: bool = False,
    actionability: ActionabilityConfig | None = None,
    persist_snapshots: bool = True,
    persist_alerts: bool = True,
) -> MonitorRunResult:
    """Run one monitor pass over all tracked variants."""
    run_id = str(uuid.uuid4())
    started = datetime.now(UTC)
    result = MonitorRunResult(run_id=run_id, started_at=started)

    if tracked_variants is None:
        tracked_variants, load_errors = _load_from_registry(database_url)
        result.errors.extend(load_errors)

    owns_client = client is None and not skip_remote
    http = client

    try:
        for tracked in tracked_variants:
            result.variants_checked += 1
            try:
                if skip_remote:
                    continue
                current = annotate_variant(tracked.variant, client=http)
                event, alert = check_variant(tracked, current, actionability=actionability)

                if event:
                    result.changes_detected += 1
                    result.events.append(event)

                if alert:
                    result.alerts_created += 1
                    result.alerts.append(alert)
                    if persist_alerts and database_url:
                        save_alert(alert, run_id=run_id, database_url=database_url)
                elif event:
                    result.log_only += 1

                if persist_snapshots and database_url and not skip_remote:
                    save_evidence_snapshot(
                        current,
                        case_id=tracked.case_id,
                        database_url=database_url,
                    )
            except Exception as exc:  # noqa: BLE001 — collect per-variant errors
                result.errors.append(f"{tracked.variant.vrs_id}: {exc}")
    finally:
        if owns_client and http is not None:
            http.close()

    result.completed_at = datetime.now(UTC)
    if persist_alerts and database_url:
        save_monitor_run(result, database_url=database_url)
    return result


def _load_from_registry(database_url: str | None) -> tuple[list[TrackedVariant], list[str]]:
    rows = list_tracked_variants(database_url)
    tracked: list[TrackedVariant] = []
    errors: list[str] = []
    for row in rows:
        if row.monitoring_status != MonitoringStatus.MONITORED.value:
            label = row.monitoring_status or "unmonitored"
            errors.append(
                f"UNMONITORED ({label}): {row.chrom}:{row.pos} {row.ref}>{row.alt} "
                f"gene={row.gene_symbol or '?'} — {row.normalization_error or 'not monitored'}"
            )
            continue
        baseline = get_baseline_evidence(row.vrs_id, database_url)
        if baseline is None:
            continue
        variant = VariantRecord(
            vrs_id=row.vrs_id,
            chrom=row.chrom,
            pos=row.pos,
            ref=row.ref,
            alt=row.alt,
            genome_build=GenomeBuild(row.genome_build),
            gene_symbol=row.gene_symbol,
        )
        tracked.append(
            TrackedVariant(
                variant=variant,
                case_id=row.case_id,
                subject_id=row.subject_id,
                baseline=baseline,
            )
        )
    return tracked, errors
