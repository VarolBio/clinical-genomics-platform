"""Archive retrospective study tests."""

from pathlib import Path

from clinical_genomics.monitor.archive_study import (
    DEFAULT_TRUTH_PATH,
    load_archive_cases,
    run_archive_study,
    write_study_artifacts,
)


def test_truth_set_loads():
    positives, negatives, meta = load_archive_cases(DEFAULT_TRUTH_PATH)
    assert len(positives) >= 10
    assert len(negatives) >= 10
    assert "simulated_old_release" in meta


def test_archive_study_runs_offline():
    report = run_archive_study(truth_path=DEFAULT_TRUTH_PATH)
    assert report.unmonitored_count == 0
    assert len(report.evaluated) == len(report.results)
    assert report.sensitivity == 1.0
    assert report.specificity == 1.0
    assert report.false_negatives == 0
    assert report.false_positives == 0


def test_write_artifacts(tmp_path: Path):
    report = run_archive_study(truth_path=DEFAULT_TRUTH_PATH)
    md = write_study_artifacts(report, output_dir=tmp_path)
    assert md.exists()
    assert (tmp_path / "results.json").exists()
    assert "Sensitivity" in md.read_text()
