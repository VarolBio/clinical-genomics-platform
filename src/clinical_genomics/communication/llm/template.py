"""Offline template-based drafter — RAG-faithful, no external API."""

from __future__ import annotations

import json
from typing import Any

from clinical_genomics.communication.llm.base import LLMClient


class TemplateLLMClient(LLMClient):
    """Deterministic drafts derived strictly from RAG context (tests + offline dev)."""

    @property
    def provider_name(self) -> str:
        return "template"

    def complete(self, system: str, user: str) -> str:
        # Extract context JSON embedded in user prompt
        start = user.find("{")
        end = user.rfind("}") + 1
        if start < 0 or end <= start:
            return _fallback_draft(system)
        context = json.loads(user[start:end])
        if "patient-friendly" in system.lower() or "patient letter" in system.lower():
            return _patient_draft(context)
        return _clinician_draft(context)


def _clinician_draft(ctx: dict[str, Any]) -> str:
    variant = ctx.get("variant", {})
    gene = variant.get("gene") or "the reported gene"
    label = f"{variant.get('chrom')}:{variant.get('pos')} {variant.get('ref')}>{variant.get('alt')}"
    lines = [
        "DRAFT — For clinician review only",
        "",
        f"An external evidence update was detected for variant {label} ({gene}).",
        "",
    ]
    for change in ctx.get("detected_changes", []):
        lines.append(f"• [{change.get('source')}] {change.get('summary')}")
        if change.get("current_clinvar"):
            lines.append(f"  [ClinVar] Current assertion(s): {', '.join(change['current_clinvar'][:3])}")

    current = (ctx.get("evidence") or {}).get("current") or {}
    if current.get("gnomad"):
        af = current["gnomad"].get("allele_frequency")
        if af is not None:
            lines.append(f"• [gnomAD] Population allele frequency: {af:.2e}")
    if current.get("acmg", {}).get("draft_tier"):
        lines.append(
            f"• [ACMG draft] Automated draft tier (not a clinical call): {current['acmg']['draft_tier']}"
        )

    lines.extend(
        [
            "",
            "This system detected a change in external databases — it did not reclassify this variant.",
            "Please review primary sources and determine whether patient recontact is appropriate.",
        ]
    )
    return "\n".join(lines)


def _patient_draft(ctx: dict[str, Any]) -> str:
    variant = ctx.get("variant", {})
    gene = variant.get("gene") or "a gene from your test"
    lines = [
        "DRAFT — For counselor review before sending to patient",
        "",
        f"We are writing to let you know that new information has been published about a variant "
        f"in the {gene} gene from your prior genetic test.",
        "",
    ]
    for change in ctx.get("detected_changes", []):
        if change.get("current_tier"):
            lines.append(
                f"Experts have updated how this variant is described in research databases "
                f"(previously: {change.get('previous_tier') or 'unclear'}; "
                f"now listed as: {change.get('current_tier')})."
            )
            break

    lines.extend(
        [
            "",
            "This does not mean your diagnosis has changed. Your genetic counselor will review "
            "this update and will contact you if a discussion is needed.",
            "",
            "Please do not make medical decisions based on this letter until you speak with your care team.",
        ]
    )
    return "\n".join(lines)


def _fallback_draft(system: str) -> str:
    if "patient" in system.lower():
        return "DRAFT — For counselor review before sending to patient\n\nInsufficient context to draft."
    return "DRAFT — For clinician review only\n\nInsufficient context to draft."
