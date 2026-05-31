"""Tests for communication eval harness."""

from clinical_genomics.communication.eval import (
    compute_metrics,
    meets_phase5_exit_criterion,
    record_evaluation,
)
from clinical_genomics.communication.models import EvalRating


def test_phase5_exit_criterion():
    evals = [
        record_evaluation("d1", "advisor", EvalRating.APPROVE_NO_EDITS),
        record_evaluation("d2", "advisor", EvalRating.APPROVE_MINOR_EDITS),
        record_evaluation("d3", "advisor", EvalRating.APPROVE_MINOR_EDITS),
        record_evaluation("d4", "advisor", EvalRating.NEEDS_MAJOR_EDITS),
    ]
    metrics = compute_metrics(evals)
    assert metrics.approval_rate == 0.75
    assert meets_phase5_exit_criterion(metrics) is False

    evals.append(record_evaluation("d5", "advisor", EvalRating.APPROVE_NO_EDITS))
    metrics = compute_metrics(evals)
    assert metrics.approval_rate == 0.8
    assert meets_phase5_exit_criterion(metrics) is False

    evals.extend(
        [
            record_evaluation("d6", "advisor", EvalRating.APPROVE_NO_EDITS),
            record_evaluation("d7", "advisor", EvalRating.APPROVE_NO_EDITS),
            record_evaluation("d8", "advisor", EvalRating.APPROVE_NO_EDITS),
            record_evaluation("d9", "advisor", EvalRating.APPROVE_NO_EDITS),
            record_evaluation("d10", "advisor", EvalRating.APPROVE_NO_EDITS),
        ]
    )
    metrics = compute_metrics(evals)
    assert metrics.approval_rate >= 0.9
    assert meets_phase5_exit_criterion(metrics) is True
