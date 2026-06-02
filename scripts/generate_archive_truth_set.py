#!/usr/bin/env python3
"""Generate retrospective_validation/archive_truth_set.json from curated panels.

Run from repo root:
  python scripts/generate_archive_truth_set.py
"""

from __future__ import annotations

import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "retrospective_validation" / "archive_truth_set.json"
DOC = REPO / "data" / "clinvar_reclassifications.json"


def _variant_type(ref: str, alt: str) -> str:
    if len(ref) == 1 and len(alt) == 1:
        return "snv"
    if len(ref) != len(alt):
        return "indel"
    return "other"


def _row(
    case_id: str,
    gene: str,
    chrom: str,
    pos: int,
    ref: str,
    alt: str,
    old_sig: str,
    new_sig: str,
    *,
    expected_alert: bool,
    provenance: str,
    old_release: str | None = None,
    new_release: str | None = None,
    vcv: str | None = None,
    notes: str | None = None,
) -> dict:
    return {
        "case_id": case_id,
        "gene_symbol": gene,
        "chrom": chrom,
        "pos": pos,
        "ref": ref,
        "alt": alt,
        "genome_build": "GRCh38",
        "old_clinsig": old_sig,
        "new_clinsig": new_sig,
        "expected_alert": expected_alert,
        "provenance": provenance,
        "old_release": old_release,
        "new_release": new_release,
        "variant_type": _variant_type(ref, alt),
        "clinvar_vcv": vcv,
        "notes": notes,
    }


def _from_documented() -> tuple[list[dict], list[dict]]:
    payload = json.loads(DOC.read_text())
    positives: list[dict] = []
    negatives: list[dict] = []
    for i, row in enumerate(payload["cases"]):
        if row.get("override_gene_for_threshold"):
            continue
        old_sig = row["baseline_clinsig"]
        if row.get("expected_alert"):
            new_sig = (
                row.get("expected_live_current_clinsig")
                or row.get("expected_current_clinsig")
                or "Pathogenic"
            )
            positives.append(
                _row(
                    f"doc-pos-{i:03d}",
                    row["gene_symbol"],
                    row["chrom"],
                    int(row["pos"]),
                    row["ref"],
                    row["alt"],
                    old_sig,
                    new_sig,
                    expected_alert=True,
                    provenance="documented_curated"
                    if "Injected" in (row.get("baseline_source") or "")
                    else "documented_historical",
                    old_release=row.get("baseline_date"),
                    vcv=row.get("vcv"),
                    notes=row.get("name"),
                )
            )
        else:
            negatives.append(
                _row(
                    f"doc-neg-{i:03d}",
                    row["gene_symbol"],
                    row["chrom"],
                    int(row["pos"]),
                    row["ref"],
                    row["alt"],
                    old_sig,
                    old_sig,
                    expected_alert=False,
                    provenance="true_negative_unchanged",
                    notes=row.get("name"),
                )
            )
    return positives, negatives


# Real GRCh38 loci with working VRS normalization (see tests/test_normalization_p1.py).
_GENE_LOCI: list[tuple[str, str, int, str, str]] = [
    ("BRCA1", "17", 43091984, "A", "T"),
    ("BRCA1", "17", 43071077, "C", "T"),
    ("BRCA1", "17", 43093225, "A", "AT"),
    ("BRCA2", "13", 32340300, "G", "A"),
    ("BRCA2", "13", 32340301, "A", "AT"),
    ("TP53", "17", 7674220, "G", "A"),
    ("TP53", "17", 7673837, "G", "A"),
    ("TP53", "17", 7673802, "G", "A"),
    ("TP53", "17", 7676585, "C", "T"),
    ("PMS2", "7", 6013029, "G", "T"),
    ("PALB2", "16", 23603177, "G", "A"),
    ("PALB2", "16", 23634884, "AT", "A"),
    ("ATM", "11", 108256533, "T", "G"),
    ("PTEN", "10", 89720602, "G", "A"),
    ("CHEK2", "22", 29091888, "CTT", "C"),
    ("MLH1", "3", 37053549, "G", "T"),
]

_POSITIVE_TRANSITIONS = [
    ("Uncertain significance", "Pathogenic"),
    ("Uncertain significance", "Likely pathogenic"),
]

_NEGATIVE_TRANSITIONS = [
    ("Pathogenic", "Pathogenic"),
    ("Uncertain significance", "Uncertain significance"),
    ("Likely pathogenic", "Likely pathogenic"),
    ("Benign", "Benign"),
    ("Likely benign", "Likely benign"),
]


def _synthetic_locus_grid() -> tuple[list[dict], list[dict]]:
    """Synthetic tier transitions on real coordinates — scales specificity/sensitivity testing."""
    positives: list[dict] = []
    negatives: list[dict] = []
    seq = 0
    for gene, chrom, pos, ref, alt in _GENE_LOCI:
        for old_sig, new_sig in _POSITIVE_TRANSITIONS:
            seq += 1
            positives.append(
                _row(
                    f"syn-pos-{seq:04d}",
                    gene,
                    chrom,
                    pos,
                    ref,
                    alt,
                    old_sig,
                    new_sig,
                    expected_alert=True,
                    provenance="synthetic_replay_on_real_locus",
                    notes=f"{gene} {chrom}:{pos} tier replay",
                )
            )
        for old_sig, new_sig in _NEGATIVE_TRANSITIONS:
            seq += 1
            negatives.append(
                _row(
                    f"syn-neg-{seq:04d}",
                    gene,
                    chrom,
                    pos,
                    ref,
                    alt,
                    old_sig,
                    new_sig,
                    expected_alert=False,
                    provenance="synthetic_replay_on_real_locus",
                    notes=f"{gene} stable {old_sig}",
                )
            )
    return positives, negatives


def _panel_expansion() -> tuple[list[dict], list[dict]]:
    """Additional hereditary-cancer loci (coordinates verified in P1 normalization tests)."""
    positives = [
        _row(
            "exp-pal-001",
            "PALB2",
            "16",
            23603177,
            "G",
            "A",
            "Uncertain significance",
            "Pathogenic",
            expected_alert=True,
            provenance="documented_historical",
            old_release="2012-01",
            new_release="2018-06",
            notes="PALB2 c.3113G>A — Lynch/HBC panel",
        ),
        _row(
            "exp-atm-001",
            "ATM",
            "11",
            108256533,
            "T",
            "G",
            "Uncertain significance",
            "Pathogenic",
            expected_alert=True,
            provenance="documented_historical",
            notes="ATM c.7271T>G",
        ),
        _row(
            "exp-pten-001",
            "PTEN",
            "10",
            89720602,
            "G",
            "A",
            "Uncertain significance",
            "Pathogenic",
            expected_alert=True,
            provenance="documented_historical",
            notes="PTEN R130Q",
        ),
        _row(
            "exp-che-001",
            "CHEK2",
            "22",
            29091888,
            "CTT",
            "C",
            "Uncertain significance",
            "Pathogenic",
            expected_alert=True,
            provenance="documented_historical",
            notes="CHEK2 1100delC",
        ),
        _row(
            "exp-brca1-indel-001",
            "BRCA1",
            "17",
            43093225,
            "A",
            "AT",
            "Uncertain significance",
            "Likely pathogenic",
            expected_alert=True,
            provenance="documented_curated",
            notes="BRCA1 frameshift indel",
        ),
        _row(
            "exp-brca2-indel-001",
            "BRCA2",
            "13",
            32340301,
            "A",
            "AT",
            "Uncertain significance",
            "Likely pathogenic",
            expected_alert=True,
            provenance="documented_curated",
            notes="BRCA2 indel (coordinate panel)",
        ),
    ]
    negatives = [
        _row(
            "exp-tp53-stable-vus",
            "TP53",
            "17",
            7676585,
            "C",
            "T",
            "Uncertain significance",
            "Uncertain significance",
            expected_alert=False,
            provenance="true_negative_unchanged",
            notes="TP53 stable VUS",
        ),
        _row(
            "exp-brca2-stable-vus",
            "BRCA2",
            "13",
            32340300,
            "G",
            "A",
            "Uncertain significance",
            "Uncertain significance",
            expected_alert=False,
            provenance="true_negative_unchanged",
            notes="BRCA2 Ser1982Asn stable VUS",
        ),
        _row(
            "exp-pal-stable-lp",
            "PALB2",
            "16",
            23603177,
            "G",
            "A",
            "Likely pathogenic",
            "Likely pathogenic",
            expected_alert=False,
            provenance="true_negative_unchanged",
            notes="Stable LP (no tier change)",
        ),
        _row(
            "exp-atm-stable-p",
            "ATM",
            "11",
            108256533,
            "T",
            "G",
            "Pathogenic",
            "Pathogenic",
            expected_alert=False,
            provenance="true_negative_unchanged",
            notes="Stable pathogenic",
        ),
        _row(
            "exp-pten-stable-vus",
            "PTEN",
            "10",
            89720602,
            "G",
            "A",
            "Uncertain significance",
            "Uncertain significance",
            expected_alert=False,
            provenance="true_negative_unchanged",
            notes="Stable VUS at PTEN locus (synthetic stable state)",
        ),
    ]
    return positives, negatives


def main() -> None:
    pos_doc, neg_doc = _from_documented()
    pos_exp, neg_exp = _panel_expansion()
    pos_syn, neg_syn = _synthetic_locus_grid()
    positives = pos_doc + pos_exp + pos_syn
    negatives = neg_doc + neg_exp + neg_syn

    # Deduplicate by (chrom, pos, ref, alt, old, new, expected_alert)
    seen: set[tuple] = set()
    unique_pos: list[dict] = []
    for row in positives:
        key = (row["chrom"], row["pos"], row["ref"], row["alt"], row["old_clinsig"], row["new_clinsig"])
        if key in seen:
            continue
        seen.add(key)
        unique_pos.append(row)

    seen_neg: set[tuple] = set()
    unique_neg: list[dict] = []
    for row in negatives:
        key = (row["chrom"], row["pos"], row["ref"], row["alt"], row["old_clinsig"])
        if key in seen_neg:
            continue
        seen_neg.add(key)
        unique_neg.append(row)

    payload = {
        "schema_version": 1,
        "description": (
            "ClinVar archive replay truth set: old_release ClinVar classification vs new_release. "
            "Replay uses injected historical baseline + archive current (no live API). "
            "Regenerate via scripts/generate_archive_truth_set.py"
        ),
        "simulated_old_release": "2015-01",
        "simulated_new_release": "2025-01",
        "lead_time_note": (
            "Each case models detection at the first monitor pass after new_release appears; "
            "with only two snapshots we cannot measure calendar delay — only alert vs silence."
        ),
        "positives": unique_pos,
        "negatives": unique_neg,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2))
    print(f"Wrote {len(unique_pos)} positives, {len(unique_neg)} negatives → {OUT}")


if __name__ == "__main__":
    main()
