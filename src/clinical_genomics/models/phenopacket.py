"""Domain models aligned with GA4GH Phenopackets v2."""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class GenomeBuild(StrEnum):
    GRCH37 = "GRCh37"
    GRCH38 = "GRCh38"


class AcmgClassification(StrEnum):
    PATHOGENIC = "Pathogenic"
    LIKELY_PATHOGENIC = "Likely pathogenic"
    VUS = "Uncertain significance"
    LIKELY_BENIGN = "Likely benign"
    BENIGN = "Benign"


class HpoTerm(BaseModel):
    id: str = Field(description="HPO term ID, e.g. HP:0001250")
    label: str | None = None


class VariantRecord(BaseModel):
    """Canonical variant stored in the registry."""

    vrs_id: str = Field(description="GA4GH VRS digest identifier")
    chrom: str
    pos: int
    ref: str
    alt: str
    genome_build: GenomeBuild
    hgvs_g: str | None = None
    gene_symbol: str | None = None
    transcript_id: str | None = None
    hgvs_c: str | None = None
    hgvs_p: str | None = None
    left_normalized: bool = True
    source_vcf: str | None = None
    monitoring_status: str = "monitored"
    normalization_error: str | None = None
    raw_record: dict[str, Any] = Field(default_factory=dict)


class ClassificationSnapshot(BaseModel):
    """Point-in-time classification from a lab or external database."""

    source: str = Field(description="e.g. lab_report, ClinVar, ClinGen")
    classification: AcmgClassification | str
    asserted_at: datetime
    evidence_summary: str | None = None
    external_id: str | None = None


class PhenopacketCase(BaseModel):
    """Minimal Phenopacket-inspired case bundle for Phase 2."""

    case_id: str
    subject_id: str
    phenotypes: list[HpoTerm] = Field(default_factory=list)
    variants: list[VariantRecord] = Field(default_factory=list)
    classifications: list[ClassificationSnapshot] = Field(default_factory=list)
    lab_report_id: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    metadata: dict[str, Any] = Field(default_factory=dict)
