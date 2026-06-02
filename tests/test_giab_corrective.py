"""Corrective GIAB fixes: bcftools path, multi-allelic, PTEN regression."""

import shutil

import pytest

from clinical_genomics.evidence.clients.clinvar_eutils import fetch_clinvar_via_eutils
from clinical_genomics.ingestion.bcftools_norm import (
    BcftoolsRequiredError,
    bcftools_version,
    is_non_anchored_representation,
    normalize_with_bcftools,
)
from clinical_genomics.ingestion.canonical import MonitoringStatus, resolve_canonical
from clinical_genomics.ingestion.vcf_parser import iter_vcf_alleles
from clinical_genomics.models import GenomeBuild

pytestmark = pytest.mark.skipif(
    shutil.which("bcftools") is None,
    reason="bcftools required for corrective normalization tests",
)


def test_bcftools_version_available():
    assert "bcftools" in bcftools_version().lower()


def test_benchmark_mode_rejects_missing_bcftools(monkeypatch):
    monkeypatch.setattr(
        "clinical_genomics.ingestion.bcftools_norm.shutil.which",
        lambda _: None,
    )
    with pytest.raises(BcftoolsRequiredError):
        normalize_with_bcftools("17", 43094466, "A", "G", genome_build=GenomeBuild.GRCH38, require_bcftools=True)


def test_pten_giab_deletion_not_t_dash():
    """GIAB PTEN CT>C must not collapse to invalid T>- (python fallback artifact)."""
    result = resolve_canonical(
        "10",
        87864103,
        "CT",
        "C",
        GenomeBuild.GRCH38,
        gene_symbol="PTEN",
        require_bcftools=True,
    )
    assert result.ok, result.error
    assert result.norm_method == "bcftools"
    assert result.variant is not None
    assert not is_non_anchored_representation(result.variant.ref, result.variant.alt)
    assert result.variant.ref != "T" or result.variant.alt != "-"
    assert result.variant.ref == "CT" and result.variant.alt == "C"


def test_resolve_canonical_rejects_python_fallback_in_benchmark_mode(monkeypatch):
    monkeypatch.setattr(
        "clinical_genomics.ingestion.canonical.normalize_with_bcftools",
        lambda *a, **k: type(
            "NR",
            (),
            {"variant": None, "method": "python"},
        )(),
    )
    result = resolve_canonical("17", 43094466, "A", "G", GenomeBuild.GRCH38, require_bcftools=True)
    assert result.status == MonitoringStatus.NORMALIZATION_FAILED


def test_multi_allelic_fixture_expands(tmp_path):
    vcf = tmp_path / "multi.vcf"
    vcf.write_text(
        "\n".join(
            [
                "##fileformat=VCFv4.2",
                "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO",
                "17\t1000\t.\tA\tG,T\t.\tPASS\t.",
                "",
            ]
        )
    )
    records = list(iter_vcf_alleles(vcf))
    assert len(records) == 2
    assert all(r.is_multi_allelic_source for r in records)
    alts = {r.variant.alt for r in records}
    assert alts == {"G", "T"}


@pytest.mark.integration
def test_clinvar_positive_control_pten():
    result = resolve_canonical(
        "10",
        87933147,
        "C",
        "T",
        GenomeBuild.GRCH38,
        gene_symbol="PTEN",
        require_bcftools=True,
    )
    assert result.ok and result.variant
    import httpx

    with httpx.Client(timeout=30.0) as client:
        ann = fetch_clinvar_via_eutils(result.variant, client=client)
    assert ann is not None and ann.assertions
