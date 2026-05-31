"""Transparent ACMG/AMP criteria evaluator — records what fired and why."""

from __future__ import annotations

from clinical_genomics.acmg import rules
from clinical_genomics.acmg.tier import derive_draft_classification, is_lof_consequence, is_synonymous
from clinical_genomics.evidence.models import (
    AcmgCriterionResult,
    AcmgEvaluation,
    ClinVarAnnotation,
    CriterionDirection,
    CriterionStrength,
    EvidenceSource,
    GnomadFrequency,
    TranscriptConsequence,
    VariantEvidenceBundle,
    VepAnnotation,
)


def _canonical_transcript(vep: VepAnnotation | None) -> TranscriptConsequence | None:
    if not vep or not vep.transcripts:
        return None
    for tx in vep.transcripts:
        if tx.canonical:
            return tx
    return vep.transcripts[0]


def _best_af(gnomad: GnomadFrequency | None) -> float | None:
    if gnomad is None:
        return None
    values = [
        gnomad.allele_frequency,
        gnomad.allele_frequency_exome,
        gnomad.allele_frequency_genome,
    ]
    present = [v for v in values if v is not None]
    return max(present) if present else None


def _clinsig_matches(clinvar: ClinVarAnnotation | None, keywords: frozenset[str]) -> list[str]:
    if clinvar is None:
        return []
    matched: list[str] = []
    for assertion in clinvar.assertions:
        sig = (assertion.clinical_significance or "").lower()
        if any(k in sig for k in keywords):
            matched.append(assertion.clinical_significance or "")
    return matched


def evaluate_acmg(bundle: VariantEvidenceBundle) -> AcmgEvaluation:
    """Evaluate ACMG criteria from joined evidence; store full trail."""
    vep = bundle.vep
    gnomad = bundle.gnomad
    clinvar = bundle.clinvar
    tx = _canonical_transcript(vep)
    af = _best_af(gnomad)
    criteria: list[AcmgCriterionResult] = []

    # --- Benign population criteria ---
    criteria.append(
        AcmgCriterionResult(
            code="BA1",
            direction=CriterionDirection.BENIGN,
            strength=CriterionStrength.STAND_ALONE,
            fired=af is not None and af > rules.BA1_AF_THRESHOLD,
            rationale=(
                f"Allele frequency {af:.6f} exceeds BA1 threshold ({rules.BA1_AF_THRESHOLD})"
                if af is not None and af > rules.BA1_AF_THRESHOLD
                else f"Allele frequency {af if af is not None else 'unknown'} does not exceed BA1 threshold"
            ),
            sources=[EvidenceSource.GNOMAD],
            supporting_values={"allele_frequency": af, "threshold": rules.BA1_AF_THRESHOLD},
        )
    )

    criteria.append(
        AcmgCriterionResult(
            code="BS1",
            direction=CriterionDirection.BENIGN,
            strength=CriterionStrength.STRONG,
            fired=af is not None and af > rules.BS1_AF_THRESHOLD,
            rationale=(
                f"Allele frequency {af:.6f} exceeds BS1 threshold ({rules.BS1_AF_THRESHOLD})"
                if af is not None and af > rules.BS1_AF_THRESHOLD
                else "Allele frequency not high enough for BS1"
            ),
            sources=[EvidenceSource.GNOMAD],
            supporting_values={"allele_frequency": af, "threshold": rules.BS1_AF_THRESHOLD},
        )
    )

    criteria.append(
        AcmgCriterionResult(
            code="PM2",
            direction=CriterionDirection.PATHOGENIC,
            strength=CriterionStrength.MODERATE,
            fired=af is not None and af < rules.PM2_AF_THRESHOLD,
            rationale=(
                f"Allele frequency {af:.6f} below PM2 threshold ({rules.PM2_AF_THRESHOLD})"
                if af is not None and af < rules.PM2_AF_THRESHOLD
                else "Variant not sufficiently rare or frequency unknown for PM2"
            ),
            sources=[EvidenceSource.GNOMAD],
            supporting_values={"allele_frequency": af, "threshold": rules.PM2_AF_THRESHOLD},
        )
    )

    # --- Computational criteria (PP3 / BP4) ---
    revel = tx.revel_score if tx else None
    cadd = tx.cadd_phred if tx else None
    spliceai = tx.spliceai_max if tx else None
    alphamissense = tx.alphamissense_score if tx else None

    pp3_fired = any(
        [
            revel is not None and revel >= rules.REVEL_PATHOGENIC_SUPPORTING,
            cadd is not None and cadd >= rules.CADD_PATHOGENIC_SUPPORTING,
            spliceai is not None and spliceai >= rules.SPLICEAI_PATHOGENIC_SUPPORTING,
            alphamissense is not None and alphamissense >= rules.ALPHAMISSENSE_PATHOGENIC_SUPPORTING,
        ]
    )
    pp3_parts = []
    if revel is not None:
        pp3_parts.append(f"REVEL={revel:.3f}")
    if cadd is not None:
        pp3_parts.append(f"CADD={cadd:.1f}")
    if spliceai is not None:
        pp3_parts.append(f"SpliceAI={spliceai:.3f}")
    if alphamissense is not None:
        pp3_parts.append(f"AlphaMissense={alphamissense:.3f}")

    criteria.append(
        AcmgCriterionResult(
            code="PP3",
            direction=CriterionDirection.PATHOGENIC,
            strength=CriterionStrength.SUPPORTING,
            fired=pp3_fired,
            rationale=(
                "Computational predictors support pathogenicity: " + ", ".join(pp3_parts)
                if pp3_fired
                else "Computational predictors do not meet PP3 thresholds"
            ),
            sources=[EvidenceSource.COMPUTATIONAL, EvidenceSource.VEP],
            supporting_values={
                "revel": revel,
                "cadd_phred": cadd,
                "spliceai_max": spliceai,
                "alphamissense": alphamissense,
            },
        )
    )

    bp4_fired = any(
        [
            revel is not None and revel <= rules.REVEL_BENIGN_SUPPORTING,
            cadd is not None and cadd <= rules.CADD_BENIGN_SUPPORTING,
        ]
    )
    criteria.append(
        AcmgCriterionResult(
            code="BP4",
            direction=CriterionDirection.BENIGN,
            strength=CriterionStrength.SUPPORTING,
            fired=bp4_fired,
            rationale=(
                "Computational predictors support benign impact"
                if bp4_fired
                else "Computational predictors do not meet BP4 thresholds"
            ),
            sources=[EvidenceSource.COMPUTATIONAL, EvidenceSource.VEP],
            supporting_values={"revel": revel, "cadd_phred": cadd},
        )
    )

    # --- BP7 synonymous ---
    consequence_terms = tx.consequence_terms if tx else []
    criteria.append(
        AcmgCriterionResult(
            code="BP7",
            direction=CriterionDirection.BENIGN,
            strength=CriterionStrength.SUPPORTING,
            fired=is_synonymous(consequence_terms),
            rationale=(
                "Synonymous variant with no predicted splice impact"
                if is_synonymous(consequence_terms)
                else "Not a synonymous variant"
            ),
            sources=[EvidenceSource.VEP],
            supporting_values={"consequence_terms": consequence_terms},
        )
    )

    # --- PVS1 LoF (simplified; gene-specific ClinGen rules required for production) ---
    gene = tx.gene_symbol if tx else None
    lof = is_lof_consequence(consequence_terms)
    criteria.append(
        AcmgCriterionResult(
            code="PVS1",
            direction=CriterionDirection.PATHOGENIC,
            strength=CriterionStrength.VERY_STRONG,
            fired=lof and gene is not None,
            rationale=(
                f"Predicted loss-of-function variant in {gene} (gene-specific validity not verified here)"
                if lof and gene
                else "Not a predicted loss-of-function variant in a validated LoF disease gene"
            ),
            sources=[EvidenceSource.VEP, EvidenceSource.CLINGEN],
            supporting_values={"gene": gene, "consequence_terms": consequence_terms},
        )
    )

    # --- PP5 / BP6 ClinVar ---
    path_sigs = _clinsig_matches(clinvar, rules.PATHOGENIC_CLINSIG_KEYWORDS)
    benign_sigs = _clinsig_matches(clinvar, rules.BENIGN_CLINSIG_KEYWORDS)

    criteria.append(
        AcmgCriterionResult(
            code="PP5",
            direction=CriterionDirection.PATHOGENIC,
            strength=CriterionStrength.SUPPORTING,
            fired=bool(path_sigs),
            rationale=(
                f"ClinVar reports pathogenic/likely pathogenic: {', '.join(path_sigs)}"
                if path_sigs
                else "No pathogenic ClinVar assertion found"
            ),
            sources=[EvidenceSource.CLINVAR],
            supporting_values={"significances": path_sigs},
        )
    )

    criteria.append(
        AcmgCriterionResult(
            code="BP6",
            direction=CriterionDirection.BENIGN,
            strength=CriterionStrength.SUPPORTING,
            fired=bool(benign_sigs),
            rationale=(
                f"ClinVar reports benign/likely benign: {', '.join(benign_sigs)}"
                if benign_sigs
                else "No benign ClinVar assertion found"
            ),
            sources=[EvidenceSource.CLINVAR],
            supporting_values={"significances": benign_sigs},
        )
    )

    draft_tier, tier_rationale = derive_draft_classification(criteria)
    return AcmgEvaluation(
        criteria=criteria,
        draft_classification=draft_tier,
        draft_classification_rationale=tier_rationale,
    )
