"""Assign GA4GH VRS identifiers to normalized variants."""

from __future__ import annotations

from ga4gh.core import ga4gh_identify
from ga4gh.vrs import models

from clinical_genomics.ingestion.normalizer import NormalizedVariant, normalize_sequence_allele
from clinical_genomics.ingestion.refget_accessions import get_refget_accession
from clinical_genomics.models import GenomeBuild, VariantRecord


def _allele_state(
    ref: str,
    alt: str,
    ref_span: int,
) -> models.LiteralSequenceExpression | models.ReferenceLengthExpression:
    """Build VRS state for SNV, insertion, or deletion."""
    if not alt:
        return models.ReferenceLengthExpression(length=ref_span, repeatSubunitLength=1)

    if len(alt) < len(ref):
        if ref.startswith(alt):
            deleted = len(ref) - len(alt)
            return models.ReferenceLengthExpression(length=deleted, repeatSubunitLength=1)
        if ref.endswith(alt):
            deleted = len(ref) - len(alt)
            return models.ReferenceLengthExpression(length=deleted, repeatSubunitLength=1)

    if len(alt) > len(ref) and ref and alt.startswith(ref):
        inserted = alt[len(ref) :]
        return models.LiteralSequenceExpression(sequence=inserted)

    return models.LiteralSequenceExpression(sequence=alt)


def _build_allele(variant: NormalizedVariant, genome_build: GenomeBuild) -> models.Allele:
    ref, alt = normalize_sequence_allele(variant.ref, variant.alt)
    refget = get_refget_accession(variant.chrom, genome_build)

    start = variant.pos - 1
    ref_span = len(ref) if ref else 1
    end = start + ref_span

    location = models.SequenceLocation(
        sequenceReference=models.SequenceReference(refgetAccession=refget),
        start=start,
        end=end,
    )

    state = _allele_state(ref, alt, ref_span)
    return models.Allele(location=location, state=state)


def assign_vrs_id(variant: NormalizedVariant, genome_build: GenomeBuild) -> str:
    """Compute a GA4GH VRS digest for a normalized variant (offline via refget map)."""
    allele = _build_allele(variant, genome_build)
    vrs_id = ga4gh_identify(allele)
    if not vrs_id:
        raise ValueError(f"Could not assign VRS ID for {variant}")
    return vrs_id


def to_variant_record(
    variant: NormalizedVariant,
    genome_build: GenomeBuild,
    *,
    source_vcf: str | None = None,
    vrs_id: str | None = None,
    **extra: object,
) -> VariantRecord:
    """Build a registry-ready VariantRecord."""
    ref, alt = normalize_sequence_allele(variant.ref, variant.alt)
    computed_vrs = vrs_id or assign_vrs_id(variant, genome_build)

    return VariantRecord(
        vrs_id=computed_vrs,
        chrom=variant.chrom,
        pos=variant.pos,
        ref=ref if ref else "-",
        alt=alt if alt else "-",
        genome_build=genome_build,
        left_normalized=True,
        source_vcf=source_vcf,
        raw_record={k: v for k, v in extra.items() if v is not None},
    )
