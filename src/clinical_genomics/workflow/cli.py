"""Workflow CLI commands."""

from __future__ import annotations

import uuid
from pathlib import Path

import click

from clinical_genomics.registry.db import init_db
from clinical_genomics.workflow.models import StructuredOutcome
from clinical_genomics.workflow.service import (
    WorkflowError,
    approve_alert,
    clear_review_queue,
    edit_and_approve_draft,
    get_case_detail,
    get_review_queue,
    list_audit_trail,
    record_outcome,
    send_to_patient,
)


@click.group("workflow")
def workflow_group() -> None:
    """Clinician review workflow (alert → draft → approve → send)."""


@workflow_group.command("queue")
@click.option("--database-url", envvar="DATABASE_URL")
def queue_cmd(database_url: str | None) -> None:
    """List the review queue."""
    init_db(database_url)
    items = get_review_queue(database_url)
    click.echo(f"{len(items)} case(s) in queue")
    for item in items:
        click.echo(
            f"  [{item.stage.value}] {item.alert_id[:8]}… {item.variant_label} "
            f"{item.gene_symbol or ''} — {item.priority}"
        )


@workflow_group.command("clear")
@click.option("--yes", is_flag=True, help="Skip confirmation prompt")
@click.option("--database-url", envvar="DATABASE_URL")
def clear_cmd(yes: bool, database_url: str | None) -> None:
    """Clear all review-queue cases (alerts, drafts, audit). Keeps variant registry."""
    init_db(database_url)
    if not yes and not click.confirm("Clear all review cases? This cannot be undone."):
        raise click.Abort()
    counts = clear_review_queue(database_url)
    total = sum(counts.values())
    click.echo(f"Cleared {total} row(s): {counts}")
    click.echo("Re-seed demo alerts: cgplatform monitor validate --seed-registry")


@workflow_group.command("show")
@click.argument("alert_id")
@click.option("--actor", help="Log view event for this actor")
@click.option("--database-url", envvar="DATABASE_URL")
def show_cmd(alert_id: str, actor: str | None, database_url: str | None) -> None:
    """Show full case detail with audit trail."""
    init_db(database_url)
    detail = get_case_detail(alert_id, actor=actor, database_url=database_url)
    if detail is None:
        raise click.ClickException(f"Alert not found: {alert_id}")
    click.echo(f"Stage: {detail.stage.value}")
    click.echo(detail.alert.clinician_summary)
    if detail.draft:
        click.echo(f"\nDraft {detail.draft.draft_id} ({detail.draft.status.value})")
        click.echo(detail.draft.patient_draft[:400])
    click.echo(f"\nAudit ({len(detail.audit_trail)} events):")
    for event in detail.audit_trail:
        click.echo(f"  {event.created_at.isoformat()} {event.action} {event.actor or ''}")


@workflow_group.command("send")
@click.argument("draft_id")
@click.option("--actor", required=True)
@click.option("--delivery-method", default="secure_portal")
@click.option("--confirm", is_flag=True, help="Required explicit confirmation")
@click.option("--database-url", envvar="DATABASE_URL")
def send_cmd(draft_id: str, actor: str, delivery_method: str, confirm: bool, database_url: str | None) -> None:
    """Send approved patient communication (logged; delivery simulated in dev)."""
    init_db(database_url)
    try:
        record = send_to_patient(
            draft_id, actor, delivery_method=delivery_method, confirm=confirm, database_url=database_url
        )
        click.echo(f"Send recorded: {record.send_id}")
        click.echo(f"Delivery method: {record.delivery_method}")
        click.echo("Message delivery is logged — integrate EHR/portal in production.")
    except WorkflowError as exc:
        raise click.ClickException(str(exc)) from exc


@workflow_group.command("outcome")
@click.argument("alert_id")
@click.option("--case-id", required=True)
@click.option("--actor", required=True)
@click.option("--recontacted/--no-recontacted", default=False)
@click.option("--method", default=None, help="Recontact method")
@click.option("--notes", default="")
@click.option("--database-url", envvar="DATABASE_URL")
def outcome_cmd(
    alert_id: str,
    case_id: str,
    actor: str,
    recontacted: bool,
    method: str | None,
    notes: str,
    database_url: str | None,
) -> None:
    """Record structured clinical outcome."""
    init_db(database_url)
    outcome = StructuredOutcome(
        outcome_id=str(uuid.uuid4()),
        case_id=case_id,
        alert_id=alert_id,
        patient_recontacted=recontacted,
        recontact_method=method,
        notes=notes or None,
        recorded_by=actor,
    )
    record_outcome(outcome, database_url)
    click.echo(f"Outcome recorded for case {case_id}")


@click.command("serve")
@click.option("--host", default="127.0.0.1")
@click.option("--port", default=8080, type=int)
@click.option("--database-url", envvar="DATABASE_URL")
def serve_cmd(host: str, port: int, database_url: str | None) -> None:
    """Start the clinician review web UI and API."""
    try:
        import uvicorn
    except ImportError as exc:
        raise click.ClickException("Install API deps: pip install -e '.[api]'") from exc

    from clinical_genomics.api.app import create_app

    app = create_app(database_url)
    click.echo(f"Review UI: http://{host}:{port}/")
    uvicorn.run(app, host=host, port=port)
