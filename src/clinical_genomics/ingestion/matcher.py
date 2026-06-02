"""Variant identity and cross-representation matching."""

from __future__ import annotations

from clinical_genomics.ingestion.canonical import CanonicalVariantResult, resolve_canonical
from clinical_genomics.ingestion.normalizer import NormalizedVariant, normalize_variant
from clinical_genomics.models import GenomeBuild, VariantRecord


class VariantNormalizationError(Exception):
    """Variant could not be normalized or assigned a VRS ID."""

    def __init__(self, message: str, result: CanonicalVariantResult) -> None:
        super().__init__(message)
        self.result = result


def normalized_from_record(variant: VariantRecord) -> NormalizedVariant:
    ref = variant.ref if variant.ref != "-" else ""
    alt = variant.alt if variant.alt != "-" else ""
    return NormalizedVariant(chrom=variant.chrom, pos=variant.pos, ref=ref, alt=alt)


def resolve_canonical_variant(
    chrom: str,
    pos: int,
    ref: str,
    alt: str,
    genome_build: GenomeBuild,
    *,
    gene_symbol: str | None = None,
) -> VariantRecord:
    """Normalize coordinates (bcftools norm) and assign VRS for matching across representations."""
    result = resolve_canonical(chrom, pos, ref, alt, genome_build, gene_symbol=gene_symbol)
    if not result.ok or result.variant is None:
        raise VariantNormalizationError(
            result.error or "normalization_failed",
            result,
        )
    return result.variant


def try_resolve_canonical_variant(
    chrom: str,
    pos: int,
    ref: str,
    alt: str,
    genome_build: GenomeBuild,
    *,
    gene_symbol: str | None = None,
) -> CanonicalVariantResult:
    """Like resolve_canonical_variant but returns a result object instead of raising."""
    return resolve_canonical(chrom, pos, ref, alt, genome_build, gene_symbol=gene_symbol)


def variants_match(a: VariantRecord, b: VariantRecord) -> bool:
    """True when two records refer to the same variant (VRS identity)."""
    if a.genome_build != b.genome_build:
        return False
    return a.vrs_id == b.vrs_id


def coordinate_key(variant: VariantRecord) -> str:
    """Secondary key for debugging (build + normalized locus)."""
    return f"{variant.genome_build.value}:{variant.chrom}:{variant.pos}:{variant.ref}:{variant.alt}"


def vrs_for_raw(
    chrom: str,
    pos: int,
    ref: str,
    alt: str,
    genome_build: GenomeBuild,
) -> str:
    return resolve_canonical_variant(chrom, pos, ref, alt, genome_build).vrs_id
