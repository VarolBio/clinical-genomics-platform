"""Variant matching and normalization tests."""

from clinical_genomics.ingestion.bcftools_norm import normalize_with_bcftools
from clinical_genomics.ingestion.liftover import liftover_coordinate
from clinical_genomics.ingestion.matcher import resolve_canonical_variant, variants_match, vrs_for_raw
from clinical_genomics.models import GenomeBuild


def test_same_variant_different_representation_matches_vrs():
    canonical = resolve_canonical_variant("17", 43093225, "A", "AT", GenomeBuild.GRCH38, gene_symbol="BRCA1")
    norm = normalize_with_bcftools("17", 43093225, "A", "AT", genome_build=GenomeBuild.GRCH38)
    resolved = resolve_canonical_variant(
        norm.variant.chrom, norm.variant.pos, norm.variant.ref, norm.variant.alt, GenomeBuild.GRCH38
    )
    assert resolved.vrs_id == canonical.vrs_id


def test_liftover_known_brca1_pair():
    result = liftover_coordinate("17", 43091984, GenomeBuild.GRCH38, GenomeBuild.GRCH37)
    assert result is not None
    assert result.chrom == "17"
    assert result.target_build == GenomeBuild.GRCH37


def test_vrs_stable_for_brca1_terminator():
    a = resolve_canonical_variant("17", 43091984, "A", "T", GenomeBuild.GRCH38, gene_symbol="BRCA1")
    b = resolve_canonical_variant("17", 43091984, "A", "T", GenomeBuild.GRCH38, gene_symbol="BRCA1")
    assert a.vrs_id == b.vrs_id
    assert a.vrs_id.startswith("ga4gh:VA.")
