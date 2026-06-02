"""Retrospective validation tests."""

from clinical_genomics.monitor.retrospective import run_retrospective_validation


def test_offline_retrospective_validation_passes():
    report = run_retrospective_validation(live=False)
    assert report.replay.false_negatives == 0
    assert report.replay.false_positives == 0
    assert report.passed is True
    assert report.sensitivity == 1.0
    assert report.specificity == 1.0
