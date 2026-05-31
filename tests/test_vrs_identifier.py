"""Tests for VRS identifier assignment."""

from clinical_genomics.ingestion.normalizer import NormalizedVariant
from clinical_genomics.ingestion.pipeline import ingest_vcf
from clinical_genomics.ingestion.vrs_identifier import assign_vrs_id
from clinical_genomics.models import GenomeBuild
from pathlib import Path

FIXTURES = Path(__file__).parent / "fixtures"


def test_assign_vrs_id_is_stable():
    variant = NormalizedVariant(chrom="17", pos=43094464, ref="G", alt="A")
    first = assign_vrs_id(variant, GenomeBuild.GRCH38)
    second = assign_vrs_id(variant, GenomeBuild.GRCH38)
    assert first == second
    assert first.startswith("ga4gh:VA.")


def test_ingest_vcf_produces_vrs_ids():
    case = ingest_vcf(
        FIXTURES / "sample_grch38.vcf",
        case_id="test-case-001",
        subject_id="subject-001",
        genome_build=GenomeBuild.GRCH38,
    )
    assert len(case.variants) == 3
    vrs_ids = {v.vrs_id for v in case.variants}
    assert len(vrs_ids) == 3
    assert all(vid.startswith("ga4gh:VA.") for vid in vrs_ids)
