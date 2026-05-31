"""Evaluation harness for communication draft quality."""

from __future__ import annotations

import uuid

from clinical_genomics.communication.models import DraftEvaluation, EvalMetrics, EvalRating


def record_evaluation(
    draft_id: str,
    reviewer: str,
    rating: EvalRating,
    *,
    notes: str | None = None,
    unsupported_claims: list[str] | None = None,
) -> DraftEvaluation:
    return DraftEvaluation(
        eval_id=str(uuid.uuid4()),
        draft_id=draft_id,
        reviewer=reviewer,
        rating=rating,
        notes=notes,
        unsupported_claims=unsupported_claims or [],
    )


def compute_metrics(evaluations: list[DraftEvaluation]) -> EvalMetrics:
    metrics = EvalMetrics(total=len(evaluations))
    for ev in evaluations:
        if ev.rating == EvalRating.APPROVE_NO_EDITS:
            metrics.approve_no_edits += 1
        elif ev.rating == EvalRating.APPROVE_MINOR_EDITS:
            metrics.approve_minor_edits += 1
        elif ev.rating == EvalRating.NEEDS_MAJOR_EDITS:
            metrics.needs_major_edits += 1
        elif ev.rating == EvalRating.UNSAFE:
            metrics.unsafe += 1
        if ev.unsupported_claims:
            metrics.unsupported_claim_rate += 1
    if metrics.total:
        metrics.unsupported_claim_rate /= metrics.total
    return metrics.compute()


def meets_phase5_exit_criterion(metrics: EvalMetrics) -> bool:
    """Phase 5 exit: ≥90% approve with no/minor edits and zero unsupported claims."""
    if metrics.total == 0:
        return False
    return metrics.approval_rate >= 0.9 and metrics.unsupported_claim_rate == 0.0
