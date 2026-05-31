"""Offline ACMG evaluator tests with synthetic evidence."""

from clinical_genomics.acmg.evaluator import evaluate_acmg
from clinical_genomics.evidence.models import (
    ClinVarAnnotation,
    ClinVarAssertion,
    GnomadFrequency,
    TranscriptConsequence,
    VariantEvidenceBundle,
    VepAnnotation,
)
from clinical_genomics.models import AcmgClassification, GenomeBuild


def _base_bundle(**kwargs) -> VariantEvidenceBundle:
    defaults = dict(
        vrs_id="ga4gh:VA.test",
        chrom="17",
        pos=43094464,
        ref="G",
        alt="A",
        genome_build=GenomeBuild.GRCH38,
    )
    defaults.update(kwargs)
    return VariantEvidenceBundle(**defaults)


def test_ba1_fires_for_common_variant():
    bundle = _base_bundle(
        gnomad=GnomadFrequency(allele_frequency=0.06),
    )
    evaluation = evaluate_acmg(bundle)
    ba1 = next(c for c in evaluation.criteria if c.code == "BA1")
    assert ba1.fired is True
    assert evaluation.draft_classification == AcmgClassification.BENIGN


def test_pm2_and_pp3_support_pathogenic():
    bundle = _base_bundle(
        gnomad=GnomadFrequency(allele_frequency=0.00001),
        vep=VepAnnotation(
            transcripts=[
                TranscriptConsequence(
                    gene_symbol="BRCA1",
                    consequence_terms=["missense_variant"],
                    revel_score=0.85,
                    cadd_phred=25.0,
                    canonical=True,
                )
            ]
        ),
        clinvar=ClinVarAnnotation(
            assertions=[ClinVarAssertion(clinical_significance="Pathogenic")]
        ),
    )
    evaluation = evaluate_acmg(bundle)
    pm2 = next(c for c in evaluation.criteria if c.code == "PM2")
    pp3 = next(c for c in evaluation.criteria if c.code == "PP3")
    pp5 = next(c for c in evaluation.criteria if c.code == "PP5")
    assert pm2.fired is True
    assert pp3.fired is True
    assert pp5.fired is True
    assert evaluation.draft_classification in {
        AcmgClassification.LIKELY_PATHOGENIC,
        AcmgClassification.PATHOGENIC,
        AcmgClassification.VUS,
    }


def test_every_criterion_has_rationale():
    bundle = _base_bundle(gnomad=GnomadFrequency(allele_frequency=0.001))
    evaluation = evaluate_acmg(bundle)
    assert len(evaluation.criteria) >= 8
    for criterion in evaluation.criteria:
        assert criterion.rationale
        assert criterion.code
