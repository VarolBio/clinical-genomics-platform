"""Baseline snapshot selection tests."""

import json
from pathlib import Path

import pytest

from clinical_genomics.evidence.models import VariantEvidenceBundle
from clinical_genomics.models import GenomeBuild
from clinical_genomics.monitor.replay import make_bundle_with_clinvar
from clinical_genomics.registry.db import get_baseline_evidence, get_latest_evidence, init_db, save_evidence_snapshot

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def db_url(tmp_path):
    url = f"sqlite+pysqlite:///{tmp_path / 'baseline.db'}"
    init_db(url)
    return url


def _bundle(vrs_id: str, sig: str) -> VariantEvidenceBundle:
    base = VariantEvidenceBundle(
        vrs_id=vrs_id,
        chrom="17",
        pos=43091984,
        ref="A",
        alt="T",
        genome_build=GenomeBuild.GRCH38,
    )
    return make_bundle_with_clinvar(base, sig)


def test_baseline_uses_earliest_snapshot(db_url):
    vrs = "ga4gh:VA.test-baseline"
    save_evidence_snapshot(_bundle(vrs, "Uncertain significance"), database_url=db_url)
    save_evidence_snapshot(_bundle(vrs, "Pathogenic"), database_url=db_url)

    baseline = get_baseline_evidence(vrs, db_url)
    latest = get_latest_evidence(vrs, db_url)
    assert baseline is not None and latest is not None
    assert baseline.clinvar.assertions[0].clinical_significance == "Uncertain significance"
    assert latest.clinvar.assertions[0].clinical_significance == "Pathogenic"
