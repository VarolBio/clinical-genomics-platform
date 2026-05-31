"""Ensembl VEP REST client for consequence and predictor annotation."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import httpx

from clinical_genomics.evidence.clients.base import build_client
from clinical_genomics.evidence.models import EvidenceSource, TranscriptConsequence, VepAnnotation
from clinical_genomics.models import GenomeBuild, VariantRecord

ENSEMBL_VEP_URL = "https://rest.ensembl.org/vep/human/region"


def _vep_region_string(variant: VariantRecord) -> str:
    ref = variant.ref if variant.ref != "-" else ""
    alt = variant.alt if variant.alt != "-" else ""
    allele = f"{ref}/{alt}" if ref or alt else "."
    return f"{variant.chrom} {variant.pos} {variant.pos} {allele} 1"


def _parse_predictors(transcript: dict[str, Any]) -> dict[str, float | None]:
    cadd = transcript.get("cadd")
    cadd_phred = None
    if isinstance(cadd, dict):
        cadd_phred = cadd.get("phred")

    revel = None
    for key in ("revel", "REVEL_score"):
        if key in transcript:
            revel = _as_float(transcript[key])
            break

    spliceai = None
    for key in ("spliceai", "SpliceAI"):
        val = transcript.get(key)
        if isinstance(val, dict):
            spliceai = max(
                (_as_float(val.get(k)) or 0.0 for k in ("DS_AG", "DS_AL", "DS_DG", "DS_DL")),
                default=None,
            )
        elif val is not None:
            spliceai = _as_float(val)

    alphamissense = None
    am = transcript.get("alphamissense") or transcript.get("AlphaMissense")
    if isinstance(am, dict):
        alphamissense = _as_float(am.get("score") or am.get("pathogenicity"))
    else:
        alphamissense = _as_float(am)

    return {
        "cadd_phred": cadd_phred,
        "revel_score": revel,
        "spliceai_max": spliceai,
        "alphamissense_score": alphamissense,
    }


def _as_float(value: object) -> float | None:
    if value is None or value == ".":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _parse_transcripts(consequences: list[dict[str, Any]]) -> list[TranscriptConsequence]:
    parsed: list[TranscriptConsequence] = []
    for tc in consequences:
        predictors = _parse_predictors(tc)
        parsed.append(
            TranscriptConsequence(
                gene_symbol=tc.get("gene_symbol"),
                transcript_id=tc.get("transcript_id"),
                consequence_terms=tc.get("consequence_terms") or [],
                hgvsc=tc.get("hgvsc"),
                hgvsp=tc.get("hgvsp"),
                impact=tc.get("impact"),
                canonical=bool(tc.get("canonical")),
                **predictors,
            )
        )
    return parsed


def fetch_vep_annotation(
    variant: VariantRecord,
    *,
    client: httpx.Client | None = None,
) -> VepAnnotation:
    """Query Ensembl VEP for transcript consequence and computational scores."""
    if variant.genome_build != GenomeBuild.GRCH38:
        raise ValueError("Ensembl VEP REST client currently supports GRCh38 only.")

    owns_client = client is None
    http = client or build_client()
    try:
        payload = {
            "variants": [_vep_region_string(variant)],
            "CADD": 1,
            "SpliceAI": 1,
            "AlphaMissense": 1,
            "canonical": 1,
            "mane": 1,
        }
        response = http.post(
            ENSEMBL_VEP_URL,
            json=payload,
            headers={"Content-Type": "application/json", "Accept": "application/json"},
        )
        response.raise_for_status()
        data = response.json()
        if not data:
            return VepAnnotation(raw={"response": []})

        record = data[0]
        transcripts = _parse_transcripts(record.get("transcript_consequences") or [])
        return VepAnnotation(
            fetched_at=datetime.now(UTC),
            most_severe_consequence=record.get("most_severe_consequence"),
            transcripts=transcripts,
            raw=record,
        )
    finally:
        if owns_client:
            http.close()
