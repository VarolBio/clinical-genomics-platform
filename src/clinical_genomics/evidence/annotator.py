"""Orchestrate evidence joins and ACMG evaluation for a variant."""

from __future__ import annotations

import httpx

from clinical_genomics.acmg.evaluator import evaluate_acmg
from clinical_genomics.evidence.clients import (
    fetch_clinvar_annotation,
    fetch_gene_diseases,
    fetch_gnomad_frequency,
    fetch_vep_annotation,
)
from clinical_genomics.evidence.models import VariantEvidenceBundle
from clinical_genomics.models import VariantRecord


def annotate_variant(
    variant: VariantRecord,
    *,
    client: httpx.Client | None = None,
    skip_remote: bool = False,
) -> VariantEvidenceBundle:
    """Join VEP, gnomAD, ClinVar, gene–disease, and ACMG evidence for one variant."""
    bundle = VariantEvidenceBundle(
        vrs_id=variant.vrs_id,
        chrom=variant.chrom,
        pos=variant.pos,
        ref=variant.ref,
        alt=variant.alt,
        genome_build=variant.genome_build,
    )

    if skip_remote:
        gene = variant.gene_symbol
        bundle.gene_diseases = fetch_gene_diseases(gene)
        bundle.acmg = evaluate_acmg(bundle)
        return bundle

    owns_client = client is None
    http = client or httpx.Client(timeout=30.0, follow_redirects=True)

    try:
        try:
            bundle.vep = fetch_vep_annotation(variant, client=http)
            canonical = _pick_canonical(bundle.vep)
            if canonical and canonical.gene_symbol:
                variant = variant.model_copy(update={"gene_symbol": canonical.gene_symbol})
                if canonical.hgvsc:
                    variant = variant.model_copy(update={"hgvs_c": canonical.hgvsc})
                if canonical.hgvsp:
                    variant = variant.model_copy(update={"hgvs_p": canonical.hgvsp})
                if canonical.transcript_id:
                    variant = variant.model_copy(update={"transcript_id": canonical.transcript_id})
        except Exception as exc:  # noqa: BLE001 — collect partial evidence
            bundle.errors.append(f"VEP: {exc}")

        try:
            bundle.gnomad = fetch_gnomad_frequency(variant, client=http)
        except Exception as exc:  # noqa: BLE001
            bundle.errors.append(f"gnomAD: {exc}")

        try:
            bundle.clinvar = fetch_clinvar_annotation(variant, vep=bundle.vep, client=http)
        except Exception as exc:  # noqa: BLE001
            bundle.errors.append(f"ClinVar: {exc}")

        bundle.gene_diseases = fetch_gene_diseases(variant.gene_symbol)
        bundle.acmg = evaluate_acmg(bundle)
        return bundle
    finally:
        if owns_client:
            http.close()


def _pick_canonical(vep):
    if vep is None or not vep.transcripts:
        return None
    for tx in vep.transcripts:
        if tx.canonical:
            return tx
    return vep.transcripts[0]
