"""Build structured RAG context from alert + evidence bundles."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from clinical_genomics.evidence.models import VariantEvidenceBundle
from clinical_genomics.monitor.models import ClinicianAlert


def build_rag_context(
    alert: ClinicianAlert,
    *,
    baseline: VariantEvidenceBundle | None = None,
    current: VariantEvidenceBundle | None = None,
) -> dict[str, Any]:
    """Serialize all facts the LLM is allowed to use — nothing else."""
    event = alert.event
    ctx: dict[str, Any] = {
        "instruction": (
            "Write ONLY using facts listed in this document. "
            "Do not use outside knowledge. Do not state that a variant was "
            "reclassified — say an evidence update was detected."
        ),
        "variant": {
            "vrs_id": event.vrs_id,
            "chrom": event.chrom,
            "pos": event.pos,
            "ref": event.ref,
            "alt": event.alt,
            "gene": event.gene_symbol,
        },
        "case": {"case_id": event.case_id, "subject_id": event.subject_id},
        "alert": {
            "priority": alert.priority.value,
            "actionability_reason": alert.actionability_reason,
            "summary": alert.clinician_summary,
        },
        "detected_changes": [
            {
                "source": c.source.value,
                "summary": c.summary,
                "previous_tier": c.previous_tier.value if c.previous_tier else None,
                "current_tier": c.current_tier.value if c.current_tier else None,
                "direction": c.direction.value,
                "previous_clinvar": c.previous_assertions,
                "current_clinvar": c.current_assertions,
                "new_criteria": c.newly_fired_criteria,
            }
            for c in event.changes
        ],
        "evidence": {},
    }

    if baseline is not None:
        ctx["evidence"]["baseline"] = _evidence_facts(baseline)
    if current is not None:
        ctx["evidence"]["current"] = _evidence_facts(current)

    return ctx


def context_hash(context: dict[str, Any]) -> str:
    payload = json.dumps(context, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode()).hexdigest()


def _evidence_facts(bundle: VariantEvidenceBundle) -> dict[str, Any]:
    facts: dict[str, Any] = {"annotated_at": bundle.annotated_at.isoformat()}

    if bundle.clinvar and bundle.clinvar.assertions:
        facts["clinvar"] = [
            {
                "significance": a.clinical_significance,
                "review_status": a.review_status,
                "condition": a.condition,
                "rcv": a.rcv_accession,
            }
            for a in bundle.clinvar.assertions
        ]

    if bundle.gnomad and bundle.gnomad.allele_frequency is not None:
        facts["gnomad"] = {
            "allele_frequency": bundle.gnomad.allele_frequency,
            "dataset": bundle.gnomad.dataset,
        }

    if bundle.vep and bundle.vep.transcripts:
        tx = bundle.vep.transcripts[0]
        facts["vep"] = {
            "gene": tx.gene_symbol,
            "consequence": tx.consequence_terms,
            "hgvsc": tx.hgvsc,
            "hgvsp": tx.hgvsp,
        }

    if bundle.acmg:
        facts["acmg"] = {
            "draft_tier": bundle.acmg.draft_classification.value if bundle.acmg.draft_classification else None,
            "fired_criteria": [c.code for c in bundle.acmg.criteria if c.fired],
        }

    if bundle.gene_diseases:
        facts["gene_diseases"] = [
            {"gene": g.gene_symbol, "disease": g.disease, "validity": g.validity}
            for g in bundle.gene_diseases
        ]

    return facts
