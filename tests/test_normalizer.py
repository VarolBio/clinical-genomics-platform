"""Tests for variant normalization."""

from clinical_genomics.ingestion.normalizer import NormalizedVariant, _left_align
from clinical_genomics.ingestion.vcf_parser import RawVcfVariant, parse_vcf
from clinical_genomics.ingestion.normalizer import normalize_variant
from pathlib import Path

FIXTURES = Path(__file__).parent / "fixtures"


def test_left_align_insertion():
    result = _left_align("17", 100, "A", "AT")
    assert result.ref == "A"
    assert result.alt == "AT"
    assert result.pos == 100


def test_left_align_deletion():
    result = _left_align("17", 100, "AT", "A")
    assert result.ref == "T"
    assert result.alt == "-"
    assert result.pos == 101


def test_normalize_vcf_indel():
    raw_variants = list(parse_vcf(FIXTURES / "sample_grch38.vcf"))
    indel = raw_variants[1]
    normalized = normalize_variant(indel)
    assert normalized.chrom == "17"
    assert normalized.pos == 43093225
