"""Monitor CLI commands."""

from __future__ import annotations

import json
from pathlib import Path

import click

from clinical_genomics.config import settings
from clinical_genomics.monitor.models import AlertStatus
from clinical_genomics.monitor.replay import run_builtin_replay
from clinical_genomics.monitor.archive_study import run_archive_study, write_study_artifacts
from clinical_genomics.monitor.retrospective import run_retrospective_validation, seed_registry_and_monitor
from clinical_genomics.monitor.runner import run_monitor
from clinical_genomics.registry.db import init_db, list_pending_alerts, update_alert_status


@click.group("monitor")
def monitor_group() -> None:
    """Longitudinal reclassification monitoring."""


@monitor_group.command("run")
@click.option("--database-url", envvar="DATABASE_URL", help="SQLAlchemy database URL")
@click.option("--skip-remote", is_flag=True, help="Dry run without fetching external APIs")
@click.option("--output", "-o", type=click.Path(path_type=Path), help="Write monitor run JSON")
def monitor_run_cmd(database_url: str | None, skip_remote: bool, output: Path | None) -> None:
    """Re-check all registry variants against current ClinVar/gnomAD evidence."""
    init_db(database_url)
    result = run_monitor(database_url=database_url, skip_remote=skip_remote)

    click.echo(f"Monitor run {result.run_id}")
    click.echo(f"  Variants checked: {result.variants_checked}")
    click.echo(f"  Changes detected: {result.changes_detected}")
    click.echo(f"  Alerts created:   {result.alerts_created}")
    click.echo(f"  Log only:         {result.log_only}")
    if result.errors:
        click.echo(f"  Errors: {len(result.errors)}")

    for alert in result.alerts:
        click.echo(f"\n[ALERT {alert.priority.value}] {alert.event.vrs_id}")
        click.echo(alert.clinician_summary)

    if output:
        output.write_text(result.model_dump_json(indent=2))
        click.echo(f"\nWrote run result to {output}")


@monitor_group.command("list-alerts")
@click.option("--database-url", envvar="DATABASE_URL", help="SQLAlchemy database URL")
@click.option("--output", "-o", type=click.Path(path_type=Path), help="Write alerts JSON")
def list_alerts_cmd(database_url: str | None, output: Path | None) -> None:
    """List pending clinician alerts awaiting review."""
    init_db(database_url)
    alerts = list_pending_alerts(database_url)
    click.echo(f"{len(alerts)} pending alert(s)")
    for alert in alerts:
        click.echo(f"\n[{alert.alert_id}] {alert.priority.value} — {alert.event.vrs_id}")
        summary = alert.clinician_summary
        click.echo(summary[:300] + ("..." if len(summary) > 300 else ""))

    if output:
        payload = [a.model_dump(mode="json") for a in alerts]
        output.write_text(json.dumps(payload, indent=2))


@monitor_group.command("review-alert")
@click.argument("alert_id")
@click.argument("action", type=click.Choice(["approve", "reject"]))
@click.option("--actor", required=True, help="Clinician or counselor identifier")
@click.option("--database-url", envvar="DATABASE_URL", help="SQLAlchemy database URL")
def review_alert_cmd(alert_id: str, action: str, actor: str, database_url: str | None) -> None:
    """Approve or reject an alert (immutable audit log). Does not send to patient."""
    init_db(database_url)
    status = AlertStatus.APPROVED if action == "approve" else AlertStatus.REJECTED
    alert = update_alert_status(alert_id, status, actor=actor, database_url=database_url)
    if alert is None:
        raise click.ClickException(f"Alert not found: {alert_id}")
    click.echo(f"Alert {alert_id} marked {status.value} by {actor}")
    click.echo("No patient communication sent — explicit send step required (Phase 6).")


@monitor_group.command("replay")
@click.option("--output", "-o", type=click.Path(path_type=Path), help="Write replay results JSON")
def replay_cmd(output: Path | None) -> None:
    """Run built-in retrospective ClinVar replay scenarios (Phase 7 prep)."""
    result = run_builtin_replay()
    click.echo(f"Replay: {result.total_cases} cases")
    click.echo(f"  True positives:  {result.true_positives}")
    click.echo(f"  False negatives: {result.false_negatives}")
    click.echo(f"  False positives: {result.false_positives}")

    for detail in result.details:
        status = "OK" if detail["expected_alert"] == detail["alerted"] else "MISS"
        click.echo(f"  [{status}] {detail['name']}: alerted={detail['alerted']}")

    if output:
        output.write_text(result.model_dump_json(indent=2))


@monitor_group.command("archive-study")
@click.option(
    "--truth-set",
    type=click.Path(exists=True, path_type=Path),
    help="Archive truth set JSON (default: retrospective_validation/archive_truth_set.json)",
)
@click.option(
    "--output-dir",
    type=click.Path(path_type=Path),
    help="Write report.md and results.json (default: retrospective_validation/)",
)
@click.option("--fail-on-miss", is_flag=True, help="Exit non-zero if any case fails expectation")
def archive_study_cmd(truth_set: Path | None, output_dir: Path | None, fail_on_miss: bool) -> None:
    """Run ClinVar archive retrospective study (offline replay, no live API).

    Produces sensitivity/specificity on the truth set with per-gene and per-variant-type breakdown.
    """
    report = run_archive_study(truth_path=truth_set)
    report_path = write_study_artifacts(report, output_dir=output_dir)

    cm = report.confusion_matrix()
    click.echo("ClinVar archive retrospective study")
    click.echo(f"  Evaluated:     {len(report.evaluated)} / {len(report.results)} cases")
    click.echo(f"  Unmonitored:   {report.unmonitored_count}")
    click.echo(f"  Sensitivity:   {report.sensitivity:.1%}")
    click.echo(f"  Specificity:   {report.specificity:.1%}")
    click.echo(f"  TP={cm['true_positives']} FN={cm['false_negatives']} "
               f"FP={cm['false_positives']} TN={cm['true_negatives']}")

    misses = report.misses()
    if misses:
        click.echo(f"\n  Misses ({len(misses)}):")
        for m in misses[:15]:
            click.echo(f"    {m.case_id}: expected={m.expected_alert} alerted={m.alerted} — {m.root_cause}")
        if len(misses) > 15:
            click.echo(f"    … and {len(misses) - 15} more (see report)")

    click.echo(f"\n  Wrote {report_path}")
    click.echo(f"  Wrote {(output_dir or report_path.parent) / 'results.json'}")

    if fail_on_miss and misses:
        raise SystemExit(1)


@monitor_group.command("validate")
@click.option(
    "--cases-file",
    type=click.Path(exists=True, path_type=Path),
    help="Documented reclassification cases JSON (default: data/clinvar_reclassifications.json)",
)
@click.option("--offline", is_flag=True, help="Use documented current sigs only (no live API calls)")
@click.option(
    "--seed-registry",
    is_flag=True,
    help="Persist variants + historical baselines and run live monitor (replaces seeded demo alerts)",
)
@click.option("--database-url", envvar="DATABASE_URL")
@click.option("--output", "-o", type=click.Path(path_type=Path))
def validate_cmd(
    cases_file: Path | None,
    offline: bool,
    seed_registry: bool,
    database_url: str | None,
    output: Path | None,
) -> None:
    """Validate reclassification detection against documented ClinVar transitions.

    Pass criteria: all cases match expected_alert; 0 false negatives; 0 false positives.
    """
    if seed_registry:
        resolved_db = database_url or settings.database_url
        init_db(resolved_db)
        report = seed_registry_and_monitor(cases_path=cases_file, database_url=resolved_db)
    else:
        report = run_retrospective_validation(cases_path=cases_file, live=not offline)

    click.echo("Retrospective validation")
    click.echo(f"  PASS: {'YES' if report.passed else 'NO'}")
    click.echo(f"  Sensitivity: {report.sensitivity:.0%}")
    click.echo(f"  Specificity: {report.specificity:.0%}")
    click.echo(f"  True positives:  {report.replay.true_positives}")
    click.echo(f"  False negatives: {report.replay.false_negatives}")
    click.echo(f"  False positives: {report.replay.false_positives}")

    for row in report.results:
        status = "PASS" if row.passed else "FAIL"
        click.echo(
            f"\n  [{status}] {row.name}\n"
            f"       baseline: {row.baseline_clinsig} → current: {row.current_clinsig or '?'} ({row.current_fetch})\n"
            f"       alerted={row.alerted} expected={row.expected_alert}  VRS={row.vrs_id[:24]}…"
        )
        if row.note:
            click.echo(f"       ! {row.note}")

    if not report.passed:
        raise SystemExit(1)

    if seed_registry:
        from clinical_genomics.workflow.service import get_review_queue

        queue = get_review_queue(resolved_db)
        click.echo(f"\nReview queue: {len(queue)} case(s) in the database.")
        if queue:
            click.echo("Open the UI: cgplatform serve  →  http://127.0.0.1:8080/")
        else:
            click.echo(
                "No alerts were saved. You need --seed-registry (not validate alone), "
                "network access for live ClinVar, and an empty queue after Clear all cases."
            )

    if output:
        payload = {
            "passed": report.passed,
            "sensitivity": report.sensitivity,
            "specificity": report.specificity,
            "results": [r.__dict__ for r in report.results],
            "replay": report.replay.model_dump(mode="json"),
        }
        output.write_text(json.dumps(payload, indent=2))
        click.echo(f"\nWrote validation report to {output}")
