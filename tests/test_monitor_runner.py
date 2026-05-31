"""Monitor runner integration tests."""

import json
from pathlib import Path

import httpx
import pytest

from clinical_genomics.evidence.models import VariantEvidenceBundle
from clinical_genomics.ingestion.pipeline import ingest_vcf
from clinical_genomics.models import GenomeBuild
from clinical_genomics.monitor.replay import make_bundle_with_clinvar
from clinical_genomics.monitor.runner import TrackedVariant, check_variant, run_monitor

FIXTURES = Path(__file__).parent / "fixtures"
MOCK_DIR = FIXTURES / "mock_responses"


def _load_mock(name: str):
    return json.loads((MOCK_DIR / name).read_text())


@pytest.fixture
def mock_http():
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "rest.ensembl.org/vep" in url:
            return httpx.Response(200, json=_load_mock("vep_brca1.json"))
        if "gnomad.broadinstitute.org" in url:
            return httpx.Response(200, json=_load_mock("gnomad_brca1.json"))
        if "api.ncbi.nlm.nih.gov" in url:
            return httpx.Response(200, json=_load_mock("clinvar_brca1.json"))
        return httpx.Response(404, json={"error": "not mocked"})

    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport) as client:
        yield client


def test_check_variant_detects_clinvar_upgrade():
    case = ingest_vcf(FIXTURES / "sample_grch38.vcf", case_id="t", subject_id="s", genome_build=GenomeBuild.GRCH38)
    variant = case.variants[0].model_copy(update={"gene_symbol": "BRCA1"})
    baseline = VariantEvidenceBundle(
        vrs_id=variant.vrs_id,
        chrom=variant.chrom,
        pos=variant.pos,
        ref=variant.ref,
        alt=variant.alt,
        genome_build=variant.genome_build,
    )
    baseline = make_bundle_with_clinvar(baseline, "Uncertain significance")
    current = make_bundle_with_clinvar(baseline, "Pathogenic")

    tracked = TrackedVariant(variant=variant, case_id="t", subject_id="s", baseline=baseline)
    event, alert = check_variant(tracked, current)
    assert event is not None
    assert alert is not None
    assert "BRCA1" in alert.clinician_summary or alert.event.gene_symbol == "BRCA1"


def test_run_monitor_with_tracked_variants(mock_http):
    case = ingest_vcf(FIXTURES / "sample_grch38.vcf", case_id="t", subject_id="s", genome_build=GenomeBuild.GRCH38)
    variant = case.variants[0]
    from clinical_genomics.evidence.annotator import annotate_variant

    baseline = annotate_variant(variant, client=mock_http)
    baseline = make_bundle_with_clinvar(baseline, "Uncertain significance")
    current = annotate_variant(variant, client=mock_http)

    tracked = TrackedVariant(variant=variant, case_id="t", subject_id="s", baseline=baseline)
    result = run_monitor(
        [tracked],
        client=mock_http,
        persist_snapshots=False,
        persist_alerts=False,
    )
    assert result.variants_checked == 1
