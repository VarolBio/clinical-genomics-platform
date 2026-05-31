"""Tests for VCF parsing."""

from pathlib import Path

from clinical_genomics.ingestion.vcf_parser import parse_vcf

FIXTURES = Path(__file__).parent / "fixtures"


def test_parse_sample_vcf():
    variants = list(parse_vcf(FIXTURES / "sample_grch38.vcf"))
    assert len(variants) == 3
    assert variants[0].chrom == "17"
    assert variants[0].ref == "G"
    assert variants[0].alt == "A"
    assert variants[0].sample_fields["SAMPLE"]["GT"] == "0/1"
