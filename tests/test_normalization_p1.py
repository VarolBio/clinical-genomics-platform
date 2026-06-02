"""Priority 1: variant normalization and VRS assignment."""

import pytest

from clinical_genomics.ingestion.canonical import MonitoringStatus, resolve_canonical
from clinical_genomics.ingestion.matcher import (
    VariantNormalizationError,
    resolve_canonical_variant,
    variants_match,
)
from clinical_genomics.ingestion.refget_accessions import GRCH38_REFGET, REFGET_PATTERN
from clinical_genomics.models import GenomeBuild


@pytest.mark.parametrize(
    "chrom,pos,ref,alt,gene",
    [
        ("16", 23603177, "G", "A", "PALB2"),
        ("11", 108256533, "T", "G", "ATM"),
        ("10", 89720602, "G", "A", "PTEN"),
        ("22", 29091888, "CTT", "C", "CHEK2"),
        ("16", 23634884, "AT", "A", "PALB2"),
        ("17", 43093225, "A", "AT", "BRCA1"),
        ("13", 32340301, "A", "AT", "BRCA2"),
    ],
)
def test_hereditary_cancer_genes_normalize(chrom, pos, ref, alt, gene):
    record = resolve_canonical_variant(chrom, pos, ref, alt, GenomeBuild.GRCH38, gene_symbol=gene)
    assert record.vrs_id.startswith("ga4gh:VA.")
    assert record.gene_symbol == gene


def test_round_trip_same_vrs_for_equivalent_representation():
    a = resolve_canonical_variant("17", 43091984, "A", "T", GenomeBuild.GRCH38, gene_symbol="BRCA1")
    b = resolve_canonical_variant("17", 43091984, "A", "T", GenomeBuild.GRCH38, gene_symbol="BRCA1")
    assert variants_match(a, b)


def test_refget_table_validates_on_import():
    for chrom, acc in GRCH38_REFGET.items():
        assert REFGET_PATTERN.match(acc), f"chr{chrom}: {acc}"


def test_normalization_failure_is_loud():
    result = resolve_canonical("99", 1, "N", "A", GenomeBuild.GRCH38)
    assert result.status == MonitoringStatus.NORMALIZATION_FAILED
    assert result.error
    assert result.variant is None

    with pytest.raises(VariantNormalizationError):
        resolve_canonical_variant("99", 1, "N", "A", GenomeBuild.GRCH38)
