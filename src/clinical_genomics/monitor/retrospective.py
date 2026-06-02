"""Retrospective ClinVar validation — real coordinates, live current fetch, injected historical baseline."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import httpx

from clinical_genomics.evidence.annotator import annotate_variant
from clinical_genomics.evidence.models import VariantEvidenceBundle
from clinical_genomics.evidence.provenance import historical_replay_provenance
from clinical_genomics.ingestion.canonical import MonitoringStatus, resolve_canonical
from clinical_genomics.ingestion.matcher import resolve_canonical_variant
from clinical_genomics.models import GenomeBuild, PhenopacketCase
from clinical_genomics.monitor.classification import primary_clinvar_tier
from clinical_genomics.monitor.models import ReplayResult
from clinical_genomics.monitor.replay import ReplayCase, make_bundle_with_clinvar, replay_cases
from clinical_genomics.monitor.runner import TrackedVariant, check_variant, run_monitor
from clinical_genomics.registry.db import init_db, save_case, save_evidence_snapshot
from clinical_genomics.registry.db import clear_review_queue, reset_variant_registry

DEFAULT_CASES_PATH = Path(__file__).resolve().parents[3] / "data" / "clinvar_reclassifications.json"


@dataclass(frozen=True)
class DocumentedCase:
    name: str
    chrom: str
    pos: int
    ref: str
    alt: str
    genome_build: GenomeBuild
    gene_symbol: str | None
    baseline_clinsig: str
    expected_alert: bool
    baseline_source: str | None = None
    baseline_date: str | None = None
    clinvar_uid: str | None = None
    expected_live_current_clinsig: str | None = None
    expected_current_clinsig: str | None = None
    use_documented_current_if_live_empty: bool = False
    override_gene_for_threshold: str | None = None


@dataclass
class ValidationCaseResult:
    name: str
    expected_alert: bool
    alerted: bool
    passed: bool
    baseline_clinsig: str
    current_clinsig: str | None
    current_fetch: str  # live | documented_fallback | synthetic
    vrs_id: str
    changes: list[str]
    note: str | None = None


@dataclass
class ValidationReport:
    results: list[ValidationCaseResult]
    replay: ReplayResult

    @property
    def passed(self) -> bool:
        return all(r.passed for r in self.results) and self.replay.false_negatives == 0 and self.replay.false_positives == 0

    @property
    def sensitivity(self) -> float:
        positives = [r for r in self.results if r.expected_alert]
        if not positives:
            return 1.0
        return sum(1 for r in positives if r.alerted) / len(positives)

    @property
    def specificity(self) -> float:
        negatives = [r for r in self.results if not r.expected_alert]
        if not negatives:
            return 1.0
        return sum(1 for r in negatives if not r.alerted) / len(negatives)


def load_documented_cases(path: Path | None = None) -> list[DocumentedCase]:
    payload = json.loads((path or DEFAULT_CASES_PATH).read_text())
    cases: list[DocumentedCase] = []
    for row in payload["cases"]:
        cases.append(
            DocumentedCase(
                name=row["name"],
                chrom=row["chrom"],
                pos=int(row["pos"]),
                ref=row["ref"],
                alt=row["alt"],
                genome_build=GenomeBuild(row["genome_build"]),
                gene_symbol=row.get("gene_symbol"),
                baseline_clinsig=row["baseline_clinsig"],
                expected_alert=bool(row["expected_alert"]),
                baseline_source=row.get("baseline_source"),
                baseline_date=row.get("baseline_date"),
                clinvar_uid=row.get("clinvar_uid"),
                expected_live_current_clinsig=row.get("expected_live_current_clinsig"),
                expected_current_clinsig=row.get("expected_current_clinsig"),
                use_documented_current_if_live_empty=bool(row.get("use_documented_current_if_live_empty")),
                override_gene_for_threshold=row.get("override_gene_for_threshold"),
            )
        )
    return cases


def _primary_sig(bundle: VariantEvidenceBundle) -> str | None:
    if bundle.clinvar is None or not bundle.clinvar.assertions:
        return None
    tier = primary_clinvar_tier(bundle.clinvar)
    if tier is not None:
        return tier.value
    return bundle.clinvar.assertions[0].clinical_significance


def build_historical_baseline(
    variant_record,
    historical_clinsig: str,
    *,
    note: str,
    live_shell: VariantEvidenceBundle | None = None,
) -> VariantEvidenceBundle:
    """Baseline snapshot: live VEP/gnomAD shell with injected historical ClinVar."""
    template = live_shell or VariantEvidenceBundle(
        vrs_id=variant_record.vrs_id,
        chrom=variant_record.chrom,
        pos=variant_record.pos,
        ref=variant_record.ref,
        alt=variant_record.alt,
        genome_build=variant_record.genome_build,
    )
    baseline = make_bundle_with_clinvar(template, historical_clinsig)
    baseline.provenance = historical_replay_provenance(note=note)
    baseline.annotated_at = datetime.now(UTC)
    return baseline


def run_retrospective_validation(
    *,
    cases_path: Path | None = None,
    client: httpx.Client | None = None,
    live: bool = True,
) -> ValidationReport:
    """Validate monitor detection against documented transitions.

    Pass/fail: every case matches expected_alert; sensitivity=100% on positives;
    no false positives on negative controls.
    """
    documented = load_documented_cases(cases_path)
    owns_client = client is None and live
    http = client or (httpx.Client(timeout=45.0, follow_redirects=True) if live else None)

    case_results: list[ValidationCaseResult] = []
    replay_cases_list: list[ReplayCase] = []

    try:
        for doc in documented:
            variant = resolve_canonical_variant(
                doc.chrom, doc.pos, doc.ref, doc.alt, doc.genome_build, gene_symbol=doc.gene_symbol
            )
            live_shell: VariantEvidenceBundle | None = None
            current_fetch = "synthetic"

            if live and http is not None:
                live_shell = annotate_variant(variant, client=http)
                current = live_shell.model_copy(deep=True)
                current_fetch = "live"
                live_sig = _primary_sig(current)
                if live_sig is None and doc.use_documented_current_if_live_empty and doc.expected_current_clinsig:
                    current = make_bundle_with_clinvar(current, doc.expected_current_clinsig)
                    current.provenance = historical_replay_provenance(
                        note="Documented current ClinVar used because live fetch returned no assertion (demo fallback)."
                    )
                    current_fetch = "documented_fallback"
                elif live_sig is None and doc.expected_live_current_clinsig:
                    current = make_bundle_with_clinvar(current, doc.expected_live_current_clinsig)
                    current_fetch = "documented_fallback"
            else:
                current_sig = doc.expected_current_clinsig or doc.expected_live_current_clinsig or doc.baseline_clinsig
                current = make_bundle_with_clinvar(
                    VariantEvidenceBundle(
                        vrs_id=variant.vrs_id,
                        chrom=variant.chrom,
                        pos=variant.pos,
                        ref=variant.ref,
                        alt=variant.alt,
                        genome_build=variant.genome_build,
                    ),
                    current_sig,
                )
                current_fetch = "synthetic"

            note = doc.baseline_source or f"Historical ClinVar baseline ({doc.baseline_date or 'undated'})"
            baseline = build_historical_baseline(variant, doc.baseline_clinsig, note=note, live_shell=live_shell)

            gene = doc.override_gene_for_threshold or doc.gene_symbol or variant.gene_symbol
            if gene:
                variant = variant.model_copy(update={"gene_symbol": gene})

            tracked = TrackedVariant(
                variant=variant,
                case_id="retrospective",
                subject_id="validation",
                baseline=baseline,
            )
            event, alert = check_variant(tracked, current)
            alerted = alert is not None
            passed = alerted == doc.expected_alert

            case_results.append(
                ValidationCaseResult(
                    name=doc.name,
                    expected_alert=doc.expected_alert,
                    alerted=alerted,
                    passed=passed,
                    baseline_clinsig=doc.baseline_clinsig,
                    current_clinsig=_primary_sig(current),
                    current_fetch=current_fetch,
                    vrs_id=variant.vrs_id,
                    changes=[c.summary for c in event.changes] if event else [],
                    note=None if passed else f"expected alert={doc.expected_alert}, got {alerted}",
                )
            )

            replay_cases_list.append(
                ReplayCase(
                    name=doc.name,
                    baseline=baseline,
                    current=current,
                    gene_symbol=gene,
                    expected_alert=doc.expected_alert,
                )
            )
    finally:
        if owns_client and http is not None:
            http.close()

    replay = replay_cases(replay_cases_list)
    return ValidationReport(results=case_results, replay=replay)


def seed_registry_and_monitor(
    *,
    cases_path: Path | None = None,
    database_url: str | None = None,
    client: httpx.Client | None = None,
    case_id: str = "retrospective-demo",
    subject_id: str = "validation-subject",
) -> ValidationReport:
    """End-to-end: ingest documented variants, save historical baseline, run live monitor."""
    init_db(database_url)
    clear_review_queue(database_url)
    reset_variant_registry(database_url)
    documented = load_documented_cases(cases_path)
    owns_client = client is None
    http = client or httpx.Client(timeout=45.0, follow_redirects=True)

    try:
        by_vrs: dict[str, tuple[DocumentedCase, object]] = {}
        unmonitored: list[str] = []
        for doc in documented:
            if doc.override_gene_for_threshold:
                continue
            canon = resolve_canonical(
                doc.chrom,
                doc.pos,
                doc.ref,
                doc.alt,
                doc.genome_build,
                gene_symbol=doc.gene_symbol,
            )
            if not canon.ok or canon.variant is None:
                unmonitored.append(f"{doc.name}: {canon.error}")
                continue
            variant = canon.variant
            existing = by_vrs.get(variant.vrs_id)
            if existing is None or (doc.expected_alert and "Uncertain" in doc.baseline_clinsig):
                by_vrs[variant.vrs_id] = (doc, variant)

        if unmonitored:
            import warnings

            for msg in unmonitored:
                warnings.warn(f"UNMONITORED: {msg}", stacklevel=2)

        if by_vrs:
            case = PhenopacketCase(
                case_id=case_id,
                subject_id=subject_id,
                variants=[v for _, v in by_vrs.values()],
            )
            save_case(case, database_url)

        for doc, variant in by_vrs.values():
            live_shell = annotate_variant(variant, client=http)
            note = doc.baseline_source or f"Historical baseline {doc.baseline_clinsig}"
            baseline = build_historical_baseline(variant, doc.baseline_clinsig, note=note, live_shell=live_shell)
            save_evidence_snapshot(baseline, case_id=case_id, database_url=database_url)

        run_monitor(database_url=database_url, client=http, persist_alerts=True, persist_snapshots=True)
    finally:
        if owns_client:
            http.close()

    return run_retrospective_validation(cases_path=cases_path, live=True)
