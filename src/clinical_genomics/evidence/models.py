"""Evidence bundle models for Phase 3 annotation."""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from clinical_genomics.evidence.provenance import EvidenceProvenance
from clinical_genomics.models import AcmgClassification, GenomeBuild


class EvidenceSource(StrEnum):
    VEP = "VEP"
    GNOMAD = "gnomAD"
    CLINVAR = "ClinVar"
    CLINGEN = "ClinGen"
    OMIM = "OMIM"
    COMPUTATIONAL = "computational"
    ACMG_RULE = "ACMG_rule"


class TranscriptConsequence(BaseModel):
    gene_symbol: str | None = None
    transcript_id: str | None = None
    consequence_terms: list[str] = Field(default_factory=list)
    hgvsc: str | None = None
    hgvsp: str | None = None
    impact: str | None = None
    canonical: bool = False
    # Predictors (when returned by VEP / dbNSFP)
    cadd_phred: float | None = None
    revel_score: float | None = None
    spliceai_max: float | None = None
    alphamissense_score: float | None = None


class VepAnnotation(BaseModel):
    source: EvidenceSource = EvidenceSource.VEP
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    most_severe_consequence: str | None = None
    transcripts: list[TranscriptConsequence] = Field(default_factory=list)
    raw: dict[str, Any] = Field(default_factory=dict)


class GnomadFrequency(BaseModel):
    source: EvidenceSource = EvidenceSource.GNOMAD
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    allele_frequency: float | None = None
    allele_frequency_exome: float | None = None
    allele_frequency_genome: float | None = None
    homozygote_count: int | None = None
    dataset: str | None = None
    url: str | None = None
    raw: dict[str, Any] = Field(default_factory=dict)


class ClinVarAssertion(BaseModel):
    rcv_accession: str | None = None
    clinical_significance: str | None = None
    review_status: str | None = None
    condition: str | None = None
    last_evaluated: str | None = None


class ClinVarAnnotation(BaseModel):
    source: EvidenceSource = EvidenceSource.CLINVAR
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    variation_id: str | None = None
    assertions: list[ClinVarAssertion] = Field(default_factory=list)
    raw: dict[str, Any] = Field(default_factory=dict)


class GeneDiseaseAssociation(BaseModel):
    source: EvidenceSource
    gene_symbol: str
    disease: str | None = None
    moi: str | None = Field(default=None, description="Mode of inheritance")
    validity: str | None = None
    external_id: str | None = None


class CriterionStrength(StrEnum):
    VERY_STRONG = "very_strong"
    STRONG = "strong"
    MODERATE = "moderate"
    SUPPORTING = "supporting"
    STAND_ALONE = "stand_alone"


class CriterionDirection(StrEnum):
    PATHOGENIC = "pathogenic"
    BENIGN = "benign"


class AcmgCriterionResult(BaseModel):
    """Single ACMG/AMP criterion evaluation with transparent rationale."""

    code: str = Field(description="e.g. BA1, PM2, PP3")
    direction: CriterionDirection
    strength: CriterionStrength
    fired: bool
    rationale: str
    sources: list[EvidenceSource] = Field(default_factory=list)
    supporting_values: dict[str, Any] = Field(default_factory=dict)


class AcmgEvaluation(BaseModel):
    """Full ACMG criteria trail — evidence for CDS, not a clinical verdict."""

    criteria: list[AcmgCriterionResult] = Field(default_factory=list)
    draft_classification: AcmgClassification | None = None
    draft_classification_rationale: str | None = Field(
        default=None,
        description="How draft tier was derived from fired criteria; requires human review.",
    )
    disclaimer: str = (
        "Draft classification for decision support only. "
        "A qualified clinician must review all evidence before clinical use."
    )


class VariantEvidenceBundle(BaseModel):
    """All evidence attached to one canonical variant."""

    vrs_id: str
    chrom: str
    pos: int
    ref: str
    alt: str
    genome_build: GenomeBuild
    annotated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    vep: VepAnnotation | None = None
    gnomad: GnomadFrequency | None = None
    clinvar: ClinVarAnnotation | None = None
    gene_diseases: list[GeneDiseaseAssociation] = Field(default_factory=list)
    acmg: AcmgEvaluation | None = None
    errors: list[str] = Field(
        default_factory=list,
        description="Non-fatal fetch/parse failures (partial evidence still returned).",
    )
    provenance: EvidenceProvenance | None = Field(
        default=None,
        description="How this bundle was assembled (live API vs replay vs synthetic).",
    )
