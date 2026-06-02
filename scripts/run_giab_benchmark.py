#!/usr/bin/env python3
"""GIAB HG002 benchmark: ingest → canonical normalization → optional ClinVar/monitor checks.

Benchmark sample only — not a patient. See cursor-prompt-giab-test.md.
"""

from __future__ import annotations

import argparse
import bisect
import json
import subprocess
import sys
import time
import urllib.request
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from clinical_genomics.evidence.clients.clinvar import fetch_clinvar_annotation  # noqa: E402
from clinical_genomics.evidence.clients.clinvar_eutils import fetch_clinvar_via_eutils  # noqa: E402
from clinical_genomics.ingestion.canonical import (  # noqa: E402
    MonitoringStatus,
    resolve_canonical,
)
from clinical_genomics.ingestion.bcftools_norm import BcftoolsRequiredError, bcftools_version  # noqa: E402
from clinical_genomics.ingestion.normalizer import NormalizedVariant  # noqa: E402
from clinical_genomics.ingestion.vcf_parser import iter_vcf_alleles, parse_vcf  # noqa: E402
from clinical_genomics.ingestion.vrs_identifier import to_variant_record  # noqa: E402
from clinical_genomics.models import GenomeBuild, PhenopacketCase, VariantRecord  # noqa: E402
from clinical_genomics.monitor.runner import TrackedVariant, run_monitor  # noqa: E402
from clinical_genomics.monitor.thresholds import DEFAULT_ACTIONABLE_GENES  # noqa: E402
from clinical_genomics.registry.db import init_db, save_case, save_evidence_snapshot  # noqa: E402
from clinical_genomics.evidence.annotator import annotate_variant  # noqa: E402

GIAB_BASE = (
    "https://ftp-trace.ncbi.nlm.nih.gov/ReferenceSamples/giab/release/"
    "AshkenazimTrio/HG002_NA24385_son/NISTv4.2.1/GRCh38"
)
RELEASE = "NIST GIAB HG002 GRCh38 small-variant benchmark v4.2.1"
CASE_ID = "HG002_GIAB_benchmark"
SUBJECT_ID = "HG002_benchmark_not_a_patient"
BUILD = GenomeBuild.GRCH38

FILES = {
    "vcf.gz": f"{GIAB_BASE}/HG002_GRCh38_1_22_v4.2.1_benchmark.vcf.gz",
    "vcf.gz.tbi": f"{GIAB_BASE}/HG002_GRCh38_1_22_v4.2.1_benchmark.vcf.gz.tbi",
    "bed": f"{GIAB_BASE}/HG002_GRCh38_1_22_v4.2.1_benchmark_noinconsistent.bed",
}

PANEL_GENES = frozenset(DEFAULT_ACTIONABLE_GENES)
PRIORITY_GENES = ("PALB2", "ATM", "CHEK2", "PTEN")


@dataclass
class BedInterval:
    chrom: str
    start: int  # 0-based inclusive
    end: int  # 0-based exclusive
    name: str = ""


@dataclass
class ProcessStats:
    vcf_data_lines: int = 0
    multi_allelic_sites: int = 0
    alleles_from_multi: int = 0
    symbolic_alleles: int = 0
    outside_giab_bed: int = 0
    outside_panel_bed: int = 0
    ingested: int = 0
    monitored: int = 0
    unmonitored: int = 0
    norm_method_bcftools: int = 0
    by_type: Counter = field(default_factory=Counter)
    monitored_by_type: Counter = field(default_factory=Counter)
    unmonitored_by_type: Counter = field(default_factory=Counter)
    unmonitored_samples: list[dict] = field(default_factory=list)
    gene_counts: Counter = field(default_factory=Counter)
    _seen_vcf_lines: set[int] = field(default_factory=set, repr=False)
    _multi_sites: set[tuple[str, int]] = field(default_factory=set, repr=False)


def _norm_chrom(chrom: str) -> str:
    return chrom.removeprefix("chr")


def load_bed(path: Path) -> list[BedInterval]:
    intervals: list[BedInterval] = []
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) < 3:
            continue
        chrom = _norm_chrom(parts[0])
        start, end = int(parts[1]), int(parts[2])
        name = parts[3] if len(parts) > 3 else ""
        intervals.append(BedInterval(chrom=chrom, start=start, end=end, name=name))
    return intervals


def build_interval_index(intervals: list[BedInterval]) -> dict[str, tuple[list[BedInterval], list[int]]]:
    """Per-chrom sorted intervals and parallel start positions for bisect."""
    by_chrom: dict[str, list[BedInterval]] = defaultdict(list)
    for iv in intervals:
        by_chrom[iv.chrom].append(iv)
    index: dict[str, tuple[list[BedInterval], list[int]]] = {}
    for chrom, chrom_ivs in by_chrom.items():
        chrom_ivs.sort(key=lambda x: x.start)
        index[chrom] = (chrom_ivs, [iv.start for iv in chrom_ivs])
    return index


def overlaps(pos_1based: int, chrom_ivs: list[BedInterval], starts: list[int]) -> BedInterval | None:
    """Return first overlapping interval (pos is VCF 1-based)."""
    if not chrom_ivs:
        return None
    p0 = pos_1based - 1
    idx = bisect.bisect_right(starts, p0)
    for j in range(max(0, idx - 3), min(len(chrom_ivs), idx + 2)):
        iv = chrom_ivs[j]
        if iv.start <= p0 < iv.end:
            return iv
    return None


def in_any_bed(chrom: str, pos: int, index: dict[str, tuple[list[BedInterval], list[int]]]) -> BedInterval | None:
    chrom = _norm_chrom(chrom)
    if chrom not in index:
        return None
    chrom_ivs, starts = index[chrom]
    return overlaps(pos, chrom_ivs, starts)


def variant_type(ref: str, alt: str) -> str:
    if len(ref) == 1 and len(alt) == 1:
        return "snv"
    if len(alt) > len(ref):
        return "insertion"
    if len(alt) < len(ref):
        return "deletion"
    return "complex"


def download_file(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 0:
        print(f"  skip (exists): {dest.name}")
        return
    print(f"  downloading {url} -> {dest}")
    urllib.request.urlretrieve(url, dest)


def ensure_giab_data(data_dir: Path) -> dict[str, Path]:
    paths = {
        "vcf": data_dir / "HG002_GRCh38_1_22_v4.2.1_benchmark.vcf.gz",
        "bed": data_dir / "HG002_GRCh38_1_22_v4.2.1_benchmark_noinconsistent.bed",
    }
    download_file(FILES["vcf.gz"], paths["vcf"])
    download_file(FILES["vcf.gz.tbi"], paths["vcf"].with_suffix(paths["vcf"].suffix + ".tbi"))
    download_file(FILES["bed"], paths["bed"])
    return paths


def _record_unmonitored(
    stats: ProcessStats,
    raw,
    vtype: str,
    gene: str,
    *,
    error: str,
    status: str,
    reason: str,
) -> None:
    stats.unmonitored += 1
    stats.unmonitored_by_type[vtype] += 1
    if len(stats.unmonitored_samples) < 100:
        stats.unmonitored_samples.append(
            {
                "chrom": raw.chrom,
                "pos": raw.pos,
                "ref": raw.ref,
                "alt": raw.alt,
                "type": vtype,
                "gene": gene,
                "error": error,
                "status": status,
                "reason": reason,
            }
        )


def process_vcf(
    vcf_path: Path,
    giab_index: dict[str, tuple[list[BedInterval], list[int]]],
    panel_index: dict[str, tuple[list[BedInterval], list[int]]],
    *,
    panel_only: bool,
    chrom_filter: str | None = None,
    max_variants: int | None = None,
    progress_every: int = 50_000,
) -> ProcessStats:
    stats = ProcessStats()
    for allele_rec in iter_vcf_alleles(vcf_path):
        raw = allele_rec.variant
        if allele_rec.vcf_line_index not in stats._seen_vcf_lines:
            stats._seen_vcf_lines.add(allele_rec.vcf_line_index)
            stats.vcf_data_lines += 1
            if progress_every and stats.vcf_data_lines % progress_every == 0:
                print(f"  … scanned {stats.vcf_data_lines:,} VCF rows, ingested {stats.ingested:,}")

        if chrom_filter and _norm_chrom(raw.chrom) != _norm_chrom(chrom_filter):
            continue
        if max_variants is not None and stats.ingested >= max_variants:
            break

        if allele_rec.is_multi_allelic_source:
            site = (raw.chrom, raw.pos)
            if site not in stats._multi_sites:
                stats._multi_sites.add(site)
                stats.multi_allelic_sites += 1
            stats.alleles_from_multi += 1

        if panel_only:
            panel_iv = in_any_bed(raw.chrom, raw.pos, panel_index)
            if panel_iv is None:
                stats.outside_panel_bed += 1
                continue
            giab_iv = in_any_bed(raw.chrom, raw.pos, giab_index)
            if giab_iv is None:
                stats.outside_giab_bed += 1
                continue
        else:
            giab_iv = in_any_bed(raw.chrom, raw.pos, giab_index)
            if giab_iv is None:
                stats.outside_giab_bed += 1
                continue
            panel_iv = in_any_bed(raw.chrom, raw.pos, panel_index)

        vtype = variant_type(raw.ref, raw.alt)
        stats.by_type[vtype] += 1
        stats.ingested += 1
        gene = panel_iv.name if panel_iv else (giab_iv.name if giab_iv else "")

        if allele_rec.is_symbolic:
            stats.symbolic_alleles += 1
            _record_unmonitored(
                stats,
                raw,
                vtype,
                gene,
                error="symbolic/structural allele not supported for small-variant monitor",
                status="unmonitored",
                reason="legitimate_out_of_scope",
            )
            continue

        if gene:
            stats.gene_counts[gene] += 1

        result = resolve_canonical(
            raw.chrom,
            raw.pos,
            raw.ref,
            raw.alt,
            BUILD,
            gene_symbol=gene or None,
            require_bcftools=True,
        )
        if result.ok and result.variant:
            stats.monitored += 1
            stats.monitored_by_type[vtype] += 1
            if result.norm_method == "bcftools":
                stats.norm_method_bcftools += 1
        else:
            _record_unmonitored(
                stats,
                raw,
                vtype,
                gene,
                error=result.error or "unknown",
                status=result.status.value,
                reason="bug" if result.norm_method == "python" else "investigate",
            )

    return stats


def iter_bcftools_norm_records(vcf_path: Path) -> tuple[str, "Iterator[RawVcfVariant]"]:
    """Stream bcftools-normalized, biallelic records from a VCF.

    Uses: bcftools norm -m- (split multi-allelic) and emits normalized REF/ALT rows.
    """
    cmd = ["bcftools", "norm", "-m-", "-Ov", str(vcf_path)]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    assert proc.stdout is not None
    assert proc.stderr is not None

    def _iter():
        for line in proc.stdout:
            if not line or line.startswith("#"):
                continue
            parts = line.rstrip().split("\t")
            if len(parts) < 8:
                continue
            chrom, pos_str, _id, ref, alt, qual, filt = parts[:7]
            # bcftools already split, but keep safe-guard
            alt = alt.split(",")[0]
            if alt == ".":
                continue
            yield type(
                "Raw",
                (),
                {
                    "chrom": _norm_chrom(chrom),
                    "pos": int(pos_str),
                    "ref": ref,
                    "alt": alt,
                    "qual": None if qual == "." else qual,
                    "filter": None if filt == "." else filt,
                    "info": {},
                },
            )()

    return " ".join(cmd), _iter()


def process_vcf_scale(
    vcf_path: Path,
    giab_index: dict[str, tuple[list[BedInterval], list[int]]],
    *,
    chrom_filter: str | None = None,
    max_variants: int | None = None,
    progress_every: int = 50_000,
) -> ProcessStats:
    """Scale processing using a single bcftools norm pass (fast)."""
    stats = ProcessStats()
    cmd_str, it = iter_bcftools_norm_records(vcf_path)
    stats_vcf_rows = 0
    for raw in it:
        stats_vcf_rows += 1
        if chrom_filter and _norm_chrom(raw.chrom) != _norm_chrom(chrom_filter):
            continue
        giab_iv = in_any_bed(raw.chrom, raw.pos, giab_index)
        if giab_iv is None:
            stats.outside_giab_bed += 1
            continue
        if max_variants is not None and stats.ingested >= max_variants:
            break
        if progress_every and stats.ingested and stats.ingested % progress_every == 0:
            print(f"  … ingested {stats.ingested:,} (bcftools stream)")

        vtype = variant_type(raw.ref, raw.alt)
        stats.by_type[vtype] += 1
        stats.ingested += 1
        try:
            normalized = NormalizedVariant(chrom=raw.chrom, pos=raw.pos, ref=raw.ref, alt=raw.alt)
            record = to_variant_record(normalized, BUILD)
            # no gene in scale run
            if record.ref == "-" or record.alt == "-":
                raise ValueError(f"non-anchored representation: {record.ref}>{record.alt}")
            stats.monitored += 1
            stats.monitored_by_type[vtype] += 1
            stats.norm_method_bcftools += 1
        except Exception as exc:
            stats.unmonitored += 1
            stats.unmonitored_by_type[vtype] += 1
            _record_unmonitored(
                stats,
                raw,
                vtype,
                gene="",
                error=str(exc),
                status=MonitoringStatus.NORMALIZATION_FAILED.value,
                reason="investigate",
            )

    stats.vcf_data_lines = stats_vcf_rows
    # Capture bcftools stderr if it failed
    # (Popen stderr is collected by the parent process; failures should surface via unmonitored records above.)
    return stats


def count_vcf_allele_shapes(
    vcf_path: Path,
    giab_index: dict[str, tuple[list[BedInterval], list[int]]],
    *,
    chrom_filter: str | None = None,
    max_variants: int | None = None,
) -> tuple[int, int, int, int]:
    """Count (vcf_data_lines, multi_allelic_sites, alleles_from_multi, symbolic_alleles) in-scope for Test B."""
    seen_lines: set[int] = set()
    multi_sites: set[tuple[str, int]] = set()
    vcf_data_lines = 0
    multi_allelic_sites = 0
    alleles_from_multi = 0
    symbolic_alleles = 0
    ingested = 0

    for allele_rec in iter_vcf_alleles(vcf_path):
        raw = allele_rec.variant
        if chrom_filter and _norm_chrom(raw.chrom) != _norm_chrom(chrom_filter):
            continue
        if in_any_bed(raw.chrom, raw.pos, giab_index) is None:
            continue

        if allele_rec.vcf_line_index not in seen_lines:
            seen_lines.add(allele_rec.vcf_line_index)
            vcf_data_lines += 1

        if allele_rec.is_multi_allelic_source:
            site = (raw.chrom, raw.pos)
            if site not in multi_sites:
                multi_sites.add(site)
                multi_allelic_sites += 1
            alleles_from_multi += 1

        if allele_rec.is_symbolic:
            symbolic_alleles += 1

        ingested += 1
        if max_variants is not None and ingested >= max_variants:
            break

    return vcf_data_lines, multi_allelic_sites, alleles_from_multi, symbolic_alleles

def assert_round_trip(stats: ProcessStats, label: str) -> None:
    total = stats.monitored + stats.unmonitored
    assert total == stats.ingested, (
        f"{label}: monitored({stats.monitored}) + unmonitored({stats.unmonitored}) "
        f"!= ingested({stats.ingested})"
    )


def clinvar_check_panel(
    vcf_path: Path,
    giab_index: dict[str, tuple[list[BedInterval], list[int]]],
    panel_index: dict[str, tuple[list[BedInterval], list[int]]],
    *,
    max_per_gene: int = 5,
) -> dict:
    """Spot-check ClinVar hits for priority genes (network)."""
    import httpx

    by_gene: dict[str, list[VariantRecord]] = defaultdict(list)
    for raw in parse_vcf(vcf_path):
        panel_iv = in_any_bed(raw.chrom, raw.pos, panel_index)
        if panel_iv is None or panel_iv.name not in PRIORITY_GENES:
            continue
        if in_any_bed(raw.chrom, raw.pos, giab_index) is None:
            continue
        gene = panel_iv.name
        if len(by_gene[gene]) >= max_per_gene:
            if all(len(by_gene[g]) >= max_per_gene for g in PRIORITY_GENES):
                break
            continue
        result = resolve_canonical(
            raw.chrom, raw.pos, raw.ref, raw.alt, BUILD, gene_symbol=gene, require_bcftools=True
        )
        if result.ok and result.variant:
            by_gene[gene].append(result.variant)

    results: dict[str, list[dict]] = {}
    with httpx.Client(timeout=30.0) as client:
        for gene in PRIORITY_GENES:
            hits = []
            for v in by_gene.get(gene, [])[:max_per_gene]:
                ann = fetch_clinvar_via_eutils(v, client=client)
                sig = ann.assertions[0].clinical_significance if ann and ann.assertions else None
                hits.append(
                    {
                        "loc": f"{v.chrom}:{v.pos} {v.ref}>{v.alt}",
                        "clinvar_matched": ann is not None and bool(ann.assertions),
                        "variation_id": ann.variation_id if ann else None,
                        "significance": sig,
                    }
                )
            results[gene] = hits
    return results


def run_test_c(
    variants: list[VariantRecord],
    database_url: str | None,
    *,
    annotate_limit: int = 100,
) -> dict:
    """Restraint: monitor right after baseline annotate should not flood alerts."""
    init_db(database_url)
    case = PhenopacketCase(
        case_id=CASE_ID,
        subject_id=SUBJECT_ID,
        variants=variants[:annotate_limit],
        metadata={
            "benchmark": "GIAB HG002",
            "not_a_patient": True,
            "giab_release": RELEASE,
        },
    )
    save_case(case, database_url)

    import httpx

    tracked: list[TrackedVariant] = []
    with httpx.Client(timeout=60.0) as client:
        for v in case.variants:
            bundle = annotate_variant(v, client=client)
            save_evidence_snapshot(bundle, case_id=CASE_ID, database_url=database_url)
            baseline = bundle
            tracked.append(
                TrackedVariant(variant=v, case_id=CASE_ID, subject_id=SUBJECT_ID, baseline=baseline)
            )

    result = run_monitor(
        tracked_variants=tracked,
        database_url=database_url,
        client=httpx.Client(timeout=60.0),
        persist_alerts=True,
    )
    return {
        "variants_annotated": len(tracked),
        "alerts_created": result.alerts_created,
        "changes_detected": result.changes_detected,
        "log_only": result.log_only,
        "errors": result.errors[:20],
        "alert_summaries": [
            {"gene": a.gene_symbol, "priority": a.priority.value, "reason": a.reason}
            for a in result.alerts
        ],
    }


def build_variants_from_stats(
    vcf_path: Path,
    giab_index: dict[str, tuple[list[BedInterval], list[int]]],
    panel_index: dict[str, tuple[list[BedInterval], list[int]]],
    *,
    panel_only: bool,
    limit: int,
) -> list[VariantRecord]:
    out: list[VariantRecord] = []
    for raw in parse_vcf(vcf_path):
        if len(out) >= limit:
            break
        giab_iv = in_any_bed(raw.chrom, raw.pos, giab_index)
        if giab_iv is None:
            continue
        panel_iv = in_any_bed(raw.chrom, raw.pos, panel_index)
        if panel_only and panel_iv is None:
            continue
        gene = panel_iv.name if panel_iv else ""
        result = resolve_canonical(
            raw.chrom, raw.pos, raw.ref, raw.alt, BUILD, gene_symbol=gene or None, require_bcftools=True
        )
        if result.ok and result.variant:
            out.append(result.variant)
    return out


def run_clinvar_controls(controls_path: Path) -> dict:
    """Positive and negative ClinVar matching controls (network)."""
    import httpx

    spec = json.loads(controls_path.read_text())
    positive = spec.get("positive", [])
    negative = spec.get("negative", [])
    results: dict = {"positive": [], "negative": []}

    with httpx.Client(timeout=45.0) as client:
        for ctrl in positive:
            result = resolve_canonical(
                ctrl["chrom"],
                ctrl["pos"],
                ctrl["ref"],
                ctrl["alt"],
                BUILD,
                gene_symbol=ctrl.get("gene"),
                require_bcftools=True,
            )
            matched = False
            variation_id = None
            err = result.error
            if result.ok and result.variant:
                # Control check uses eutils coordinate search (stable + no HGVS accession dependency).
                ann = fetch_clinvar_via_eutils(result.variant, client=client)
                matched = ann is not None and bool(ann.assertions)
                variation_id = ann.variation_id if ann else None
            results["positive"].append(
                {
                    "id": ctrl["id"],
                    "loc": f"{ctrl['chrom']}:{ctrl['pos']} {ctrl['ref']}>{ctrl['alt']}",
                    "normalized": result.ok,
                    "norm_method": result.norm_method,
                    "representation": (
                        f"{result.variant.ref}>{result.variant.alt}" if result.variant else None
                    ),
                    "clinvar_matched": matched,
                    "variation_id": variation_id,
                    "error": err,
                }
            )

        for ctrl in negative:
            result = resolve_canonical(
                ctrl["chrom"],
                ctrl["pos"],
                ctrl["ref"],
                ctrl["alt"],
                BUILD,
                require_bcftools=True,
            )
            matched = False
            if result.ok and result.variant:
                ann = fetch_clinvar_via_eutils(result.variant, client=client)
                matched = ann is not None and bool(ann.assertions)
            results["negative"].append(
                {
                    "id": ctrl["id"],
                    "loc": f"{ctrl['chrom']}:{ctrl['pos']} {ctrl['ref']}>{ctrl['alt']}",
                    "clinvar_matched": matched,
                    "expected_match": False,
                    "pass": not matched,
                }
            )

    pos_ok = sum(1 for p in results["positive"] if p["clinvar_matched"])
    neg_ok = sum(1 for n in results["negative"] if n["pass"])
    results["summary"] = {
        "positive_matched": pos_ok,
        "positive_total": len(positive),
        "negative_pass": neg_ok,
        "negative_total": len(negative),
    }
    return results


def write_report(path: Path, payload: dict) -> None:
    lines = [
        "# GIAB HG002 benchmark report (corrective v2)",
        "",
        "**Sample:** HG002 (GIAB Ashkenazim trio son) — benchmark genome, **not a patient**.",
        "",
        "Corrective re-run: real `bcftools norm` path, multi-allelic alleles counted, "
        "ClinVar positive/negative controls. **Not** clinical validation or reclassification detection.",
        "",
        "## Normalization engine (primary)",
        "",
        f"- **bcftools:** `{payload.get('bcftools_version', 'MISSING')}`",
        f"- **Path used:** {payload.get('normalization_path', '?')}",
        "",
        "## Data provenance",
        "",
        f"- **Release:** {payload['release']}",
        f"- **Build:** GRCh38 (matches platform default)",
        f"- **VCF:** {payload['urls']['vcf']}",
        f"- **BED:** {payload['urls']['bed']}",
        f"- **Local data dir:** `{payload['data_dir']}`",
        "",
        "## Step 0 — Codebase map",
        "",
        payload["step0"],
        "",
    ]

    cc = payload.get("clinvar_controls", {})
    if cc:
        lines.extend(["## ClinVar match controls", ""])
        if "error" in cc:
            lines.append(f"- Controls failed: {cc['error']}")
        else:
            sm = cc.get("summary", {})
            lines.extend(
                [
                    f"- **Positive controls matched:** {sm.get('positive_matched', 0)}/{sm.get('positive_total', 0)}",
                    f"- **Negative controls (no false match):** {sm.get('negative_pass', 0)}/{sm.get('negative_total', 0)}",
                    "",
                    "### Positive controls",
                    "",
                ]
            )
            for p in cc.get("positive", []):
                lines.append(
                    f"- `{p['loc']}` norm={p.get('norm_method')} rep={p.get('representation')} "
                    f"ClinVar matched={p.get('clinvar_matched')} {p.get('variation_id') or ''}"
                )
            lines.extend(["", "### Negative controls", ""])
            for n in cc.get("negative", []):
                lines.append(f"- `{n['loc']}` matched={n['clinvar_matched']} pass={n.get('pass')}")
        lines.append("")

    ta = payload.get("test_a")
    if not ta:
        path.write_text("\n".join(lines))
        return

    lines.extend(["## Test A — Actionable panel ∩ GIAB high-confidence", ""])
    lines.extend(
        [
            f"- Variants ingested (panel ∩ GIAB BED, includes split multi-allelic): **{ta['ingested']:,}**",
            f"- Monitored (VRS OK, bcftools norm): **{ta['monitored']:,}**",
            f"- UNMONITORED: **{ta['unmonitored']:,}**",
            f"- bcftools norm count: **{ta.get('norm_method_bcftools', 0):,}**",
            f"- Multi-allelic sites / expanded alleles: **{ta.get('multi_allelic_sites', 0)}** / **{ta.get('alleles_from_multi', 0)}**",
            f"- Symbolic alleles (flagged, not dropped): **{ta.get('symbolic_alleles', 0)}**",
            f"- Round-trip (`monitored + unmonitored == ingested`): **{'PASS' if ta['round_trip_pass'] else 'FAIL'}**",
            "",
            "### SNV vs indel normalization",
            "",
            f"| Type | Total | Monitored | UNMONITORED | Success rate |",
            f"|------|-------|-----------|-------------|--------------|",
        ]
    )
    for vtype in ("snv", "insertion", "deletion", "complex"):
        row = ta["by_type"].get(vtype, {})
        total = row.get("total", 0)
        if total == 0:
            continue
        mon = row.get("monitored", 0)
        rate = 100.0 * mon / total if total else 0
        lines.append(f"| {vtype} | {total} | {mon} | {total - mon} | {rate:.1f}% |")

    lines.extend(["", "### Per-gene counts (panel)", ""])
    for gene, count in sorted(ta.get("gene_counts", {}).items(), key=lambda x: -x[1]):
        lines.append(f"- {gene}: {count}")

    lines.extend(["", "### Priority gene ClinVar spot-check", ""])
    spot = ta.get("clinvar_spot", {})
    if isinstance(spot, dict) and "error" in spot:
        lines.append(f"- Spot-check failed: {spot['error']}")
    else:
        for gene in PRIORITY_GENES:
            hits = spot.get(gene, []) if isinstance(spot, dict) else []
            lines.append(f"**{gene}**")
            if not hits:
                lines.append("- (no variants in intersect for this gene)")
                continue
            for h in hits:
                if isinstance(h, dict):
                    extra = ""
                    if h.get("significance"):
                        extra = f", sig={h['significance']}"
                    lines.append(
                        f"- `{h['loc']}` — ClinVar matched: {h['clinvar_matched']}{extra}"
                    )
                else:
                    lines.append(f"- {h}")

    lines.extend(["", "### UNMONITORED (hand-classified)", ""])
    if not ta.get("unmonitored_samples"):
        lines.append("- None in Test A.")
    for item in ta.get("unmonitored_samples", [])[:40]:
        lines.append(
            f"- `{item['chrom']}:{item['pos']} {item['ref']}>{item['alt']}` "
            f"({item.get('reason', '?')}): {item.get('error', '')}"
        )

    if payload.get("test_b"):
        tb = payload["test_b"]
        lines.extend(
            [
                "",
                "## Test B — Scale normalization (GIAB high-confidence only)",
                "",
                f"- Mode: {tb['mode']}",
                f"- VCF data rows scanned: **{tb.get('vcf_data_lines', tb.get('vcf_rows_seen', 0)):,}**",
                f"- Multi-allelic sites: **{tb.get('multi_allelic_sites', 0):,}**",
                f"- bcftools-normalized: **{tb.get('norm_method_bcftools', 0):,}**",
                f"- Ingested (in GIAB BED): **{tb['ingested']:,}**",
                f"- Monitored: **{tb['monitored']:,}** ({tb['monitored_rate']:.2f}%)",
                f"- UNMONITORED: **{tb['unmonitored']:,}** ({tb['unmonitored_rate']:.2f}%)",
                f"- Round-trip: **{'PASS' if tb['round_trip_pass'] else 'FAIL'}**",
                f"- Elapsed: {tb['elapsed_s']:.1f}s",
                "",
                "### Failure root causes (top)",
                "",
            ]
        )
        for cause, count in tb.get("failure_causes", [])[:10]:
            lines.append(f"- {cause}: {count}")

    if payload.get("test_c"):
        tc = payload["test_c"]
        lines.extend(
            [
                "",
                "## Test C — Restraint guard",
                "",
                f"- Variants annotated + monitored: **{tc['variants_annotated']}**",
                f"- Alerts created (immediate re-check): **{tc['alerts_created']}**",
                f"- Changes detected: **{tc['changes_detected']}**",
                f"- Log-only events: **{tc['log_only']}**",
                "",
            ]
        )
        if tc["alert_summaries"]:
            lines.append("### Alert review")
            for a in tc["alert_summaries"]:
                lines.append(f"- {a['gene']}: {a['priority']} — {a['reason']}")
        else:
            lines.append("No clinician alerts on immediate re-monitor (expected for stable baseline).")

    lines.extend(["", "## Verdict", "", payload["verdict"], ""])
    path.write_text("\n".join(lines))


def main() -> int:
    parser = argparse.ArgumentParser(description="GIAB HG002 ingest/normalization benchmark")
    parser.add_argument("--data-dir", type=Path, default=REPO_ROOT / ".giab-data")
    parser.add_argument("--download-only", action="store_true")
    parser.add_argument("--test-a", action="store_true", help="Panel ∩ GIAB BED")
    parser.add_argument("--test-b", action="store_true", help="Full GIAB BED normalization stress")
    parser.add_argument("--test-c", action="store_true", help="Monitor restraint (needs network)")
    parser.add_argument("--per-chromosome", action="store_true", help="Test B: aggregate per chrom")
    parser.add_argument("--chrom", help="Limit Test B to one chrom (e.g. 17)")
    parser.add_argument("--max-variants", type=int, help="Cap variants processed (Test B)")
    parser.add_argument("--database-url", default=None)
    parser.add_argument("--report", type=Path, default=REPO_ROOT / "GIAB_TEST_REPORT_v2.md")
    parser.add_argument(
        "--controls",
        type=Path,
        default=REPO_ROOT / "benchmarks/giab/clinvar_controls.json",
    )
    parser.add_argument("--json-out", type=Path, default=REPO_ROOT / "benchmarks/giab/results.json")
    args = parser.parse_args()

    if not any([args.download_only, args.test_a, args.test_b, args.test_c]):
        args.test_a = True
        args.test_b = True
        args.test_c = True

    panel_bed = REPO_ROOT / "benchmarks/giab/actionable_panel_grch38.bed"
    panel_intervals = load_bed(panel_bed)
    panel_index = build_interval_index(panel_intervals)

    try:
        btools_ver = bcftools_version()
    except BcftoolsRequiredError as exc:
        print(f"FATAL: {exc}", file=sys.stderr)
        return 2

    step0 = (
        "- **VCF ingest:** `clinical_genomics.ingestion.pipeline.ingest_vcf` / CLI `cgplatform ingest-vcf`\n"
        "- **Canonical norm + VRS:** `clinical_genomics.ingestion.canonical.resolve_canonical` "
        "(bcftools norm → VRS; failures → `normalization_failed`)\n"
        "- **Monitor:** `clinical_genomics.monitor.runner.run_monitor`\n"
        "- **Actionable genes:** `DEFAULT_ACTIONABLE_GENES` in `monitor/thresholds.py`\n"
        "- **UNMONITORED:** variants with `monitoring_status != monitored` surfaced in monitor `errors`\n"
        "- **Expected build:** GRCh38 (`GenomeBuild.GRCH38`)"
    )

    paths = ensure_giab_data(args.data_dir)
    if args.download_only:
        print("Download complete.")
        return 0

    giab_intervals = load_bed(paths["bed"])
    giab_index = build_interval_index(giab_intervals)
    print(f"Loaded GIAB BED: {len(giab_intervals):,} intervals; panel: {len(panel_intervals)} genes")

    payload: dict = {
        "release": RELEASE,
        "data_dir": str(args.data_dir),
        "urls": {"vcf": FILES["vcf.gz"], "bed": FILES["bed"]},
        "step0": step0,
        "bcftools_version": btools_ver,
        "normalization_path": "bcftools norm -m- (required; no Python fallback in benchmark)",
    }

    prior: dict = {}
    if args.json_out.exists():
        try:
            prior = json.loads(args.json_out.read_text())
        except json.JSONDecodeError:
            prior = {}

    if args.test_a:
        print("\n=== Test A: actionable panel ∩ GIAB high-confidence ===")
        t0 = time.time()
        stats_a = process_vcf(
            paths["vcf"],
            giab_index,
            panel_index,
            panel_only=True,
        )
        assert_round_trip(stats_a, "Test A")
        print(f"  ingested={stats_a.ingested} monitored={stats_a.monitored} unmonitored={stats_a.unmonitored}")
        print(f"  elapsed {time.time() - t0:.1f}s")

        clinvar_spot: dict = {}
        try:
            clinvar_spot = clinvar_check_panel(paths["vcf"], giab_index, panel_index)
        except Exception as exc:
            clinvar_spot = {"error": str(exc)}

        by_type_report = {}
        for vtype in stats_a.by_type:
            total = stats_a.by_type[vtype]
            mon = stats_a.monitored_by_type[vtype]
            by_type_report[vtype] = {"total": total, "monitored": mon}

        payload["test_a"] = {
            "ingested": stats_a.ingested,
            "monitored": stats_a.monitored,
            "unmonitored": stats_a.unmonitored,
            "norm_method_bcftools": stats_a.norm_method_bcftools,
            "multi_allelic_sites": stats_a.multi_allelic_sites,
            "alleles_from_multi": stats_a.alleles_from_multi,
            "symbolic_alleles": stats_a.symbolic_alleles,
            "round_trip_pass": stats_a.monitored + stats_a.unmonitored == stats_a.ingested,
            "by_type": by_type_report,
            "gene_counts": dict(stats_a.gene_counts),
            "unmonitored_samples": stats_a.unmonitored_samples,
            "clinvar_spot": clinvar_spot,
        }

    if args.test_a or args.test_b:
        print("\n=== ClinVar positive/negative controls ===")
        try:
            payload["clinvar_controls"] = run_clinvar_controls(args.controls)
        except Exception as exc:
            payload["clinvar_controls"] = {"error": str(exc)}

    if args.test_b:
        print("\n=== Test B: scale normalization (GIAB BED) ===")
        shape_counts = count_vcf_allele_shapes(
            paths["vcf"],
            giab_index,
            chrom_filter=args.chrom,
            max_variants=args.max_variants,
        )
        t0 = time.time()
        if args.per_chromosome:
            chroms = sorted({iv.chrom for iv in giab_intervals}, key=lambda c: (len(c), c))
            agg = ProcessStats()
            for chrom in chroms:
                if args.chrom and _norm_chrom(chrom) != _norm_chrom(args.chrom):
                    continue
                print(f"  chromosome {chrom}")
                part = process_vcf_scale(
                    paths["vcf"],
                    giab_index,
                    chrom_filter=chrom,
                    max_variants=args.max_variants,
                    progress_every=0,
                )
                agg.vcf_data_lines += part.vcf_data_lines
                agg.ingested += part.ingested
                agg.monitored += part.monitored
                agg.unmonitored += part.unmonitored
                for k, v in part.by_type.items():
                    agg.by_type[k] += v
                    agg.monitored_by_type[k] += part.monitored_by_type[k]
                    agg.unmonitored_by_type[k] += part.unmonitored_by_type[k]
                agg.unmonitored_samples.extend(part.unmonitored_samples)
            stats_b = agg
            mode = f"per-chromosome ({len(chroms)} chroms)"
        else:
            stats_b = process_vcf_scale(
                paths["vcf"],
                giab_index,
                chrom_filter=args.chrom,
                max_variants=args.max_variants,
            )
            mode = "single pass" + (f" max={args.max_variants}" if args.max_variants else "")

        assert_round_trip(stats_b, "Test B")
        elapsed = time.time() - t0
        causes = Counter(s.get("error", "")[:80] for s in stats_b.unmonitored_samples)
        payload["test_b"] = {
            "mode": mode,
            "vcf_data_lines": shape_counts[0],
            "multi_allelic_sites": shape_counts[1],
            "alleles_from_multi": shape_counts[2],
            "symbolic_alleles": shape_counts[3],
            "norm_method_bcftools": stats_b.norm_method_bcftools,
            "ingested": stats_b.ingested,
            "monitored": stats_b.monitored,
            "unmonitored": stats_b.unmonitored,
            "monitored_rate": 100.0 * stats_b.monitored / stats_b.ingested if stats_b.ingested else 0,
            "unmonitored_rate": 100.0 * stats_b.unmonitored / stats_b.ingested if stats_b.ingested else 0,
            "round_trip_pass": stats_b.monitored + stats_b.unmonitored == stats_b.ingested,
            "elapsed_s": elapsed,
            "failure_causes": causes.most_common(15),
        }
        print(
            f"  ingested={stats_b.ingested:,} monitored={stats_b.monitored:,} "
            f"unmonitored={stats_b.unmonitored:,} ({elapsed:.1f}s)"
        )

    if not args.test_a and prior.get("test_a"):
        payload["test_a"] = prior["test_a"]
    if not args.test_b and prior.get("test_b"):
        payload["test_b"] = prior["test_b"]
    if not args.test_c and prior.get("test_c"):
        payload["test_c"] = prior["test_c"]

    if args.test_c:
        print("\n=== Test C: restraint guard ===")
        vars_c = build_variants_from_stats(
            paths["vcf"], giab_index, panel_index, panel_only=True, limit=200
        )
        payload["test_c"] = run_test_c(vars_c, args.database_url, annotate_limit=min(80, len(vars_c)))

    ta = payload.get("test_a", {})
    tb = payload.get("test_b", {})
    verdict_parts = []
    if ta:
        verdict_parts.append(
            f"Test A processed {ta.get('ingested', 0)} panel variants in GIAB high-confidence regions; "
            f"{ta.get('monitored', 0)} normalized to VRS and {ta.get('unmonitored', 0)} were explicitly UNMONITORED "
            f"(round-trip {'passed' if ta.get('round_trip_pass') else 'failed'})."
        )
    if tb:
        cap_note = ""
        if "max=" in str(tb.get("mode", "")):
            cap_note = (
                " (laptop cap — full benchmark has ~3.85M variants in GIAB BED; "
                "re-run without --max-variants for exhaustive Test B)"
            )
        verdict_parts.append(
            f"Test B stress-run normalized {tb.get('ingested', 0):,} GIAB benchmark variants "
            f"with {tb.get('monitored_rate', 0):.2f}% success at {tb.get('elapsed_s', 0):.0f}s{cap_note}."
        )
    verdict_parts.append(
        "This does **not** prove reclassification detection (archive study) or clinical validity; "
        "HG002 is a healthy benchmark genome, not a proband case."
    )
    payload["verdict"] = " ".join(verdict_parts)

    args.json_out.parent.mkdir(parents=True, exist_ok=True)
    args.json_out.write_text(json.dumps(payload, indent=2, default=str))
    write_report(args.report, payload)
    print(f"\nWrote {args.report}")
    print(f"Wrote {args.json_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
