"""Post-generation guardrails for clinical communication drafts."""

from __future__ import annotations

import re
from typing import Any

from clinical_genomics.communication.models import GuardrailResult

FORBIDDEN_PHRASES = [
    r"\breclassified to pathogenic\b",
    r"\breclassified as pathogenic\b",
    r"\bconfirmed pathogenic\b",
    r"\bdefinitely disease[- ]causing\b",
    r"\byou have\b.*\bcancer\b",
    r"\bshould have\b.*\bsurgery\b",
    r"\bwe recommend\b.*\b(mastectomy|oophorectomy|screening)\b",
    r"\bdiagnosed with\b",
    r"\bvariant is pathogenic\b",
    r"\bresolved\b.*\bVUS\b",
]

REQUIRED_MARKERS = {
    "clinician": r"\bDRAFT\b.*\bclinician review\b",
    "patient": r"\bDRAFT\b.*\b(counselor|patient)\b",
}


def validate_draft(
    text: str,
    *,
    audience: str,
    allowed_facts: dict[str, Any],
) -> GuardrailResult:
    """Validate a draft against guardrails and evidence grounding."""
    errors: list[str] = []
    warnings: list[str] = []

    if not re.search(REQUIRED_MARKERS[audience], text, re.IGNORECASE | re.DOTALL):
        errors.append(f"Missing required DRAFT marker for {audience} audience")

    for pattern in FORBIDDEN_PHRASES:
        if re.search(pattern, text, re.IGNORECASE):
            errors.append(f"Forbidden phrasing detected: /{pattern}/")

    grounded, grounding_warnings = _check_grounding(text, allowed_facts)
    warnings.extend(grounding_warnings)
    if not grounded:
        errors.append("Draft contains claims not supported by supplied evidence context")

    if audience == "patient" and _estimate_avg_word_length(text) > 7.5:
        warnings.append("Patient draft may be above target reading level (long words)")

    return GuardrailResult(passed=len(errors) == 0, errors=errors, warnings=warnings)


def _estimate_avg_word_length(text: str) -> float:
    words = re.findall(r"[A-Za-z]+", text)
    if not words:
        return 0.0
    return sum(len(w) for w in words) / len(words)


def _check_grounding(text: str, context: dict[str, Any]) -> tuple[bool, list[str]]:
    """Simple grounding: extract allowed tokens from context; flag suspicious clinical claims."""
    warnings: list[str] = []
    allowed = _allowed_tokens(context)
    text_lower = text.lower()

    # Flag specific clinical outcome words if gene not in context
    suspicious_terms = ["mastectomy", "chemotherapy", "radiation", "lifetime risk", "penetrance"]
    for term in suspicious_terms:
        if term in text_lower and term not in allowed:
            return False, [f"Unsupported term in draft: {term}"]

    # Gene mention should be in context if present
    variant = context.get("variant", {})
    gene = (variant.get("gene") or "").lower()
    if gene and gene not in text_lower and "gene" in text_lower:
        warnings.append(f"Draft mentions a gene but not specifically {gene}")

    return True, warnings


def _allowed_tokens(context: dict[str, Any]) -> set[str]:
    import json

    blob = json.dumps(context, default=str).lower()
    tokens = set(re.findall(r"[a-z0-9_./:-]+", blob))
    return tokens
