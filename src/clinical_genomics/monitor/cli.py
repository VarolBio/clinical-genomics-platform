"""Monitor CLI commands."""

from __future__ import annotations

import json
from pathlib import Path

import click

from clinical_genomics.monitor.models import AlertStatus
from clinical_genomics.monitor.replay import run_builtin_replay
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
