"""ClinVar archive retrospective study (Priority 2).

Replays monitor detection using old-release vs new-release ClinVar classifications
from ``retrospective_validation/archive_truth_set.json`` — no live API required.
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from clinical_genomics.evidence.models import VariantEvidenceBundle
from clinical_genomics.ingestion.canonical import resolve_canonical
from clinical_genomics.models import GenomeBuild
from clinical_genomics.monitor.retrospective import build_historical_baseline
from clinical_genomics.monitor.replay import ReplayCase, make_bundle_with_clinvar, replay_cases
from clinical_genomics.monitor.runner import TrackedVariant, check_variant

DEFAULT_TRUTH_PATH = (
    Path(__file__).resolve().parents[3] / "retrospective_validation" / "archive_truth_set.json"
)
DEFAULT_REPORT_DIR = Path(__file__).resolve().parents[3] / "retrospective_validation"


@dataclass(frozen=True)
class ArchiveCase:
    case_id: str
    gene_symbol: str
    chrom: str
    pos: int
    ref: str
    alt: str
    genome_build: GenomeBuild
    old_clinsig: str
    new_clinsig: str
    expected_alert: bool
    provenance: str
    variant_type: str
    old_release: str | None = None
    new_release: str | None = None
    clinvar_vcv: str | None = None
    notes: str | None = None


@dataclass
class ArchiveCaseResult:
    case_id: str
    gene_symbol: str
    variant_type: str
    provenance: str
    expected_alert: bool
    alerted: bool
    passed: bool
    vrs_id: str | None
    old_clinsig: str
    new_clinsig: str
    changes: list[str] = field(default_factory=list)
    skip_reason: str | None = None
    root_cause: str | None = None


@dataclass
class ArchiveStudyReport:
    """Full retrospective study output."""

    meta: dict
    results: list[ArchiveCaseResult]
    replay: object  # ReplayResult
    unmonitored_count: int = 0

    @property
    def evaluated(self) -> list[ArchiveCaseResult]:
        return [r for r in self.results if r.skip_reason is None]

    @property
    def positives(self) -> list[ArchiveCaseResult]:
        return [r for r in self.evaluated if r.expected_alert]

    @property
    def negatives(self) -> list[ArchiveCaseResult]:
        return [r for r in self.evaluated if not r.expected_alert]

    @property
    def sensitivity(self) -> float:
        pos = self.positives
        if not pos:
            return 1.0
        return sum(1 for r in pos if r.alerted) / len(pos)

    @property
    def specificity(self) -> float:
        neg = self.negatives
        if not neg:
            return 1.0
        return sum(1 for r in neg if not r.alerted) / len(neg)

    @property
    def true_positives(self) -> int:
        return sum(1 for r in self.positives if r.alerted)

    @property
    def false_negatives(self) -> int:
        return sum(1 for r in self.positives if not r.alerted)

    @property
    def false_positives(self) -> int:
        return sum(1 for r in self.negatives if r.alerted)

    @property
    def true_negatives(self) -> int:
        return sum(1 for r in self.negatives if not r.alerted)

    def confusion_matrix(self) -> dict[str, int]:
        return {
            "true_positives": self.true_positives,
            "false_negatives": self.false_negatives,
            "false_positives": self.false_positives,
            "true_negatives": self.true_negatives,
        }

    def stratify(self, key: str) -> dict[str, dict[str, int]]:
        """Per-group TP/FN/FP/TN counts."""
        groups: dict[str, dict[str, int]] = defaultdict(
            lambda: {"tp": 0, "fn": 0, "fp": 0, "tn": 0, "n": 0}
        )
        for r in self.evaluated:
            k = getattr(r, key, "unknown") or "unknown"
            groups[k]["n"] += 1
            if r.expected_alert and r.alerted:
                groups[k]["tp"] += 1
            elif r.expected_alert and not r.alerted:
                groups[k]["fn"] += 1
            elif not r.expected_alert and r.alerted:
                groups[k]["fp"] += 1
            else:
                groups[k]["tn"] += 1
        return dict(groups)

    def misses(self) -> list[ArchiveCaseResult]:
        return [r for r in self.evaluated if not r.passed]


def load_archive_cases(path: Path | None = None) -> tuple[list[ArchiveCase], list[ArchiveCase], dict]:
    payload = json.loads((path or DEFAULT_TRUTH_PATH).read_text())
    positives = [_parse_case(row) for row in payload["positives"]]
    negatives = [_parse_case(row) for row in payload["negatives"]]
    return positives, negatives, payload


def _parse_case(row: dict) -> ArchiveCase:
    return ArchiveCase(
        case_id=row["case_id"],
        gene_symbol=row["gene_symbol"],
        chrom=row["chrom"],
        pos=int(row["pos"]),
        ref=row["ref"],
        alt=row["alt"],
        genome_build=GenomeBuild(row.get("genome_build", "GRCh38")),
        old_clinsig=row["old_clinsig"],
        new_clinsig=row["new_clinsig"],
        expected_alert=bool(row["expected_alert"]),
        provenance=row.get("provenance", "unknown"),
        variant_type=row.get("variant_type", "other"),
        old_release=row.get("old_release"),
        new_release=row.get("new_release"),
        clinvar_vcv=row.get("clinvar_vcv"),
        notes=row.get("notes"),
    )


def _replay_one(case: ArchiveCase) -> tuple[ArchiveCaseResult, ReplayCase | None]:
    canon = resolve_canonical(
        case.chrom,
        case.pos,
        case.ref,
        case.alt,
        case.genome_build,
        gene_symbol=case.gene_symbol,
    )
    if not canon.ok or canon.variant is None:
        return (
            ArchiveCaseResult(
                case_id=case.case_id,
                gene_symbol=case.gene_symbol,
                variant_type=case.variant_type,
                provenance=case.provenance,
                expected_alert=case.expected_alert,
                alerted=False,
                passed=False,
                vrs_id=None,
                old_clinsig=case.old_clinsig,
                new_clinsig=case.new_clinsig,
                skip_reason="unmonitored",
                root_cause=canon.error or "normalization_failed",
            ),
            None,
        )

    variant = canon.variant
    note = (
        f"Archive replay {case.old_release or 'old'} → {case.new_release or 'new'} "
        f"({case.provenance})"
    )
    baseline = build_historical_baseline(
        variant,
        case.old_clinsig,
        note=note,
        live_shell=None,
    )
    template = VariantEvidenceBundle(
        vrs_id=variant.vrs_id,
        chrom=variant.chrom,
        pos=variant.pos,
        ref=variant.ref,
        alt=variant.alt,
        genome_build=variant.genome_build,
    )
    current = make_bundle_with_clinvar(
        template,
        case.new_clinsig,
        provenance_note=f"ClinVar archive current ({case.new_release or 'new release'})",
    )

    tracked = TrackedVariant(
        variant=variant.model_copy(update={"gene_symbol": case.gene_symbol}),
        case_id="archive-study",
        subject_id="archive",
        baseline=baseline,
    )
    event, alert = check_variant(tracked, current)
    alerted = alert is not None
    passed = alerted == case.expected_alert
    root_cause = None
    if not passed:
        if case.expected_alert and not alerted:
            root_cause = "false_negative — tier change did not meet actionability threshold"
        elif not case.expected_alert and alerted:
            root_cause = "false_positive — alert on stable or non-actionable transition"

    result = ArchiveCaseResult(
        case_id=case.case_id,
        gene_symbol=case.gene_symbol,
        variant_type=case.variant_type,
        provenance=case.provenance,
        expected_alert=case.expected_alert,
        alerted=alerted,
        passed=passed,
        vrs_id=variant.vrs_id,
        old_clinsig=case.old_clinsig,
        new_clinsig=case.new_clinsig,
        changes=[c.summary for c in event.changes] if event else [],
        root_cause=root_cause,
    )
    replay = ReplayCase(
        name=case.case_id,
        baseline=baseline,
        current=current,
        gene_symbol=case.gene_symbol,
        expected_alert=case.expected_alert,
    )
    return result, replay


def run_archive_study(*, truth_path: Path | None = None) -> ArchiveStudyReport:
    """Run full archive replay study (offline)."""
    positives, negatives, meta = load_archive_cases(truth_path)
    all_cases = positives + negatives
    results: list[ArchiveCaseResult] = []
    replay_list: list[ReplayCase] = []

    for case in all_cases:
        result, replay_case = _replay_one(case)
        results.append(result)
        if replay_case is not None:
            replay_list.append(replay_case)

    replay = replay_cases(replay_list)
    unmonitored = sum(1 for r in results if r.skip_reason)

    return ArchiveStudyReport(
        meta=meta,
        results=results,
        replay=replay,
        unmonitored_count=unmonitored,
    )


def write_study_artifacts(
    report: ArchiveStudyReport,
    output_dir: Path | None = None,
) -> Path:
    """Write report.md and results.json under retrospective_validation/."""
    out = output_dir or DEFAULT_REPORT_DIR
    out.mkdir(parents=True, exist_ok=True)

    cm = report.confusion_matrix()
    by_gene = report.stratify("gene_symbol")
    by_vtype = report.stratify("variant_type")
    by_prov = report.stratify("provenance")

    misses = report.misses()
    lines = [
        "# ClinVar archive retrospective study",
        "",
        f"**Cases in truth set:** {len(report.results)} "
        f"({len(report.positives)} expected alerts, {len(report.negatives)} expected silent)",
        f"**Evaluated:** {len(report.evaluated)} | **Unmonitored (skipped):** {report.unmonitored_count}",
        "",
        "## Summary",
        "",
        f"| Metric | Value |",
        f"|--------|-------|",
        f"| Sensitivity | {report.sensitivity:.1%} |",
        f"| Specificity | {report.specificity:.1%} |",
        f"| True positives | {cm['true_positives']} |",
        f"| False negatives | {cm['false_negatives']} |",
        f"| False positives | {cm['false_positives']} |",
        f"| True negatives | {cm['true_negatives']} |",
        "",
        "## Confusion matrix",
        "",
        "```",
        f"                    Alerted    Silent",
        f"Expected alert      {cm['true_positives']:>6}    {cm['false_negatives']:>6}",
        f"Expected silent     {cm['false_positives']:>6}    {cm['true_negatives']:>6}",
        "```",
        "",
        "## Lead time",
        "",
        report.meta.get("lead_time_note", "N/A"),
        "",
        "## Stratification by gene",
        "",
        "| Gene | N | TP | FN | FP | TN |",
        "|------|---|----|----|----|-----|",
    ]
    for gene in sorted(by_gene):
        g = by_gene[gene]
        lines.append(f"| {gene} | {g['n']} | {g['tp']} | {g['fn']} | {g['fp']} | {g['tn']} |")

    lines.extend(
        [
            "",
            "## Stratification by variant type",
            "",
            "| Type | N | TP | FN | FP | TN |",
            "|------|---|----|----|----|-----|",
        ]
    )
    for vtype in sorted(by_vtype):
        g = by_vtype[vtype]
        lines.append(f"| {vtype} | {g['n']} | {g['tp']} | {g['fn']} | {g['fp']} | {g['tn']} |")

    lines.extend(
        [
            "",
            "## Stratification by provenance",
            "",
            "| Provenance | N | TP | FN | FP | TN |",
            "|------------|---|----|----|----|-----|",
        ]
    )
    for prov in sorted(by_prov):
        g = by_prov[prov]
        lines.append(f"| {prov} | {g['n']} | {g['tp']} | {g['fn']} | {g['fp']} | {g['tn']} |")

    lines.extend(["", "## Misses (honest catalog)", ""])
    if not misses:
        lines.append("No misses — all evaluated cases matched expectation.")
    else:
        for m in misses:
            lines.append(
                f"- **{m.case_id}** ({m.gene_symbol}, {m.variant_type}): "
                f"expected alert={m.expected_alert}, got {m.alerted}. "
                f"{m.old_clinsig} → {m.new_clinsig}. {m.root_cause or ''}"
            )
            if m.changes:
                lines.append(f"  - changes: {', '.join(m.changes)}")

    lines.extend(
        [
            "",
            "## Honest limitations",
            "",
            "- Many cases use **synthetic tier transitions on real GRCh38 loci** "
            "(provenance `synthetic_replay_on_real_locus`), not independent ClinVar release diffs.",
            "- Documented historical positives are a small subset; see `validation_audit.md`.",
            "- Lead time is modeled as immediate detection at the new-release snapshot.",
            "- Refresh truth set: `python scripts/generate_archive_truth_set.py`",
            "",
            "*Engineering study — not clinical validation.*",
        ]
    )

    report_md = out / "report.md"
    report_md.write_text("\n".join(lines) + "\n")

    results_json = {
        "meta": report.meta,
        "summary": {
            "sensitivity": report.sensitivity,
            "specificity": report.specificity,
            **cm,
            "unmonitored": report.unmonitored_count,
            "evaluated": len(report.evaluated),
        },
        "stratify_gene": by_gene,
        "stratify_variant_type": by_vtype,
        "stratify_provenance": by_prov,
        "misses": [
            {
                "case_id": m.case_id,
                "gene": m.gene_symbol,
                "expected_alert": m.expected_alert,
                "alerted": m.alerted,
                "root_cause": m.root_cause,
                "changes": m.changes,
            }
            for m in misses
        ],
        "results": [r.__dict__ for r in report.results],
    }
    (out / "results.json").write_text(json.dumps(results_json, indent=2))
    return report_md
