"""Retrospective ClinVar replay tests."""

from clinical_genomics.monitor.replay import run_builtin_replay, would_alert_for_transition


def test_builtin_replay_zero_false_negatives():
    result = run_builtin_replay()
    assert result.false_negatives == 0
    assert result.true_positives >= 2


def test_would_alert_vus_to_pathogenic_brca1():
    assert would_alert_for_transition("BRCA1", "Uncertain significance", "Pathogenic") is True


def test_would_not_alert_non_actionable_gene():
    assert would_alert_for_transition("GENE1", "Uncertain significance", "Pathogenic") is False
