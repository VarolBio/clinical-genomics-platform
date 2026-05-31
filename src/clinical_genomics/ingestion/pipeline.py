"""VCF ingestion pipeline: parse → normalize → VRS → registry."""

from __future__ import annotations

from pathlib import Path

from clinical_genomics.ingestion.normalizer import normalize_variant
from clinical_genomics.ingestion.vcf_parser import parse_vcf
from clinical_genomics.ingestion.vrs_identifier import to_variant_record
from clinical_genomics.models import GenomeBuild, PhenopacketCase, VariantRecord


def ingest_vcf(
    vcf_path: Path | str,
    *,
    case_id: str,
    subject_id: str,
    genome_build: GenomeBuild = GenomeBuild.GRCH38,
) -> PhenopacketCase:
    """Ingest a VCF into a PhenopacketCase with canonical variant records."""
    path = Path(vcf_path)
    variants: list[VariantRecord] = []

    for raw in parse_vcf(path):
        normalized = normalize_variant(raw)
        record = to_variant_record(
            normalized,
            genome_build,
            source_vcf=str(path),
            qual=raw.qual,
            filter=raw.filter,
            info=raw.info,
        )
        variants.append(record)

    return PhenopacketCase(
        case_id=case_id,
        subject_id=subject_id,
        variants=variants,
        metadata={"source_vcf": str(path), "genome_build": genome_build.value},
    )
