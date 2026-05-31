"""Annotator integration tests with mocked HTTP responses."""

import json
from pathlib import Path

import httpx
import pytest

from clinical_genomics.evidence.annotator import annotate_variant
from clinical_genomics.ingestion.pipeline import ingest_vcf
from clinical_genomics.models import GenomeBuild

FIXTURES = Path(__file__).parent / "fixtures"
MOCK_DIR = FIXTURES / "mock_responses"


def _load_mock(name: str) -> dict | list:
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


def test_annotate_variant_with_mocked_apis(mock_http):
    case = ingest_vcf(
        FIXTURES / "sample_grch38.vcf",
        case_id="test",
        subject_id="subj",
        genome_build=GenomeBuild.GRCH38,
    )
    variant = case.variants[0]  # BRCA1 SNV
    bundle = annotate_variant(variant, client=mock_http)

    assert bundle.vep is not None
    assert bundle.vep.transcripts[0].gene_symbol == "BRCA1"
    assert bundle.gnomad is not None
    assert bundle.clinvar is not None
    assert bundle.acmg is not None
    assert bundle.acmg.draft_classification is not None
    fired_codes = {c.code for c in bundle.acmg.criteria if c.fired}
    assert "PP5" in fired_codes or "PM2" in fired_codes


def test_annotate_skip_remote():
    case = ingest_vcf(
        FIXTURES / "sample_grch38.vcf",
        case_id="test",
        subject_id="subj",
        genome_build=GenomeBuild.GRCH38,
    )
    bundle = annotate_variant(case.variants[0], skip_remote=True)
    assert bundle.vep is None
    assert bundle.acmg is not None
