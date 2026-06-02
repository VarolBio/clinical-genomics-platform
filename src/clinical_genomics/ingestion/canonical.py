"""Canonical variant normalization pipeline (bcftools norm → VRS).

Applied identically to registry variants and validation fixtures so matching is consistent.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum

from clinical_genomics.ingestion.bcftools_norm import (
    BcftoolsRequiredError,
    is_non_anchored_representation,
    normalize_with_bcftools,
)
from clinical_genomics.ingestion.normalizer import NormalizedVariant
from clinical_genomics.ingestion.vrs_identifier import assign_vrs_id, to_variant_record
from clinical_genomics.models import GenomeBuild, VariantRecord

REFGET_PATTERN = re.compile(r"^SQ\.[0-9A-Za-z_\-]{32}$")


class MonitoringStatus(StrEnum):
    MONITORED = "monitored"
    UNMONITORED = "unmonitored"
    NORMALIZATION_FAILED = "normalization_failed"


@dataclass(frozen=True)
class CanonicalVariantResult:
    """Outcome of canonical normalization + VRS assignment."""

    status: MonitoringStatus
    variant: VariantRecord | None = None
    normalized: NormalizedVariant | None = None
    norm_method: str | None = None
    error: str | None = None
    coordinate_key: str | None = None

    @property
    def ok(self) -> bool:
        return self.status == MonitoringStatus.MONITORED and self.variant is not None


def coordinate_key(
    chrom: str,
    pos: int,
    ref: str,
    alt: str,
    genome_build: GenomeBuild,
) -> str:
    return f"{genome_build.value}:{chrom}:{pos}:{ref}:{alt}"


def resolve_canonical(
    chrom: str,
    pos: int,
    ref: str,
    alt: str,
    genome_build: GenomeBuild,
    *,
    gene_symbol: str | None = None,
    require_bcftools: bool = False,
) -> CanonicalVariantResult:
    """Normalize with bcftools (or Python fallback), assign VRS, or return loud failure."""
    coord = coordinate_key(chrom, pos, ref, alt, genome_build)
    try:
        norm_result = normalize_with_bcftools(
            chrom, pos, ref, alt, genome_build=genome_build, require_bcftools=require_bcftools
        )
        if require_bcftools and norm_result.method != "bcftools":
            raise BcftoolsRequiredError(
                f"benchmark requires bcftools norm but got method={norm_result.method}"
            )
        normalized = norm_result.variant
        if is_non_anchored_representation(normalized.ref, normalized.alt):
            return CanonicalVariantResult(
                status=MonitoringStatus.NORMALIZATION_FAILED,
                error=f"non-anchored representation after norm: {normalized.ref}>{normalized.alt}",
                norm_method=norm_result.method,
                coordinate_key=coord,
            )
        record = to_variant_record(normalized, genome_build)
        if gene_symbol:
            record = record.model_copy(update={"gene_symbol": gene_symbol})
        return CanonicalVariantResult(
            status=MonitoringStatus.MONITORED,
            variant=record,
            normalized=normalized,
            norm_method=norm_result.method,
            coordinate_key=coord,
        )
    except Exception as exc:
        return CanonicalVariantResult(
            status=MonitoringStatus.NORMALIZATION_FAILED,
            error=str(exc),
            coordinate_key=coord,
        )
