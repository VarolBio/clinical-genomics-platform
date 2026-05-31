"""Communication CLI commands."""

from __future__ import annotations

import json
from pathlib import Path

import click

from clinical_genomics.communication.eval import compute_metrics, meets_phase5_exit_criterion, record_evaluation
from clinical_genomics.communication.generator import generate_communication_draft
from clinical_genomics.communication.models import DraftStatus, EvalRating
from clinical_genomics.evidence.models import VariantEvidenceBundle
from clinical_genomics.monitor.models import ClinicianAlert
from clinical_genomics.registry.db import (
    get_alert_by_id,
    get_draft_by_id,
    init_db,
    list_evaluations,
    save_communication_draft,
    save_evaluation,
    update_draft_review,
)


@click.group("communicate")
def communicate_group() -> None:
    """Draft clinician and patient communications (human review required)."""


@communicate_group.command("draft")
@click.option("--alert-id", help="Alert ID from monitor run")
@click.option("--alert-json", type=click.Path(exists=True, path_type=Path), help="Alert JSON file")
@click.option("--baseline-evidence", type=click.Path(exists=True, path_type=Path))
@click.option("--current-evidence", type=click.Path(exists=True, path_type=Path))
@click.option("--provider", default="auto", type=click.Choice(["auto", "template", "anthropic"]))
@click.option("--save/--no-save", default=False)
@click.option("--database-url", envvar="DATABASE_URL")
@click.option("--output", "-o", type=click.Path(path_type=Path))
def draft_cmd(
    alert_id: str | None,
    alert_json: Path | None,
    baseline_evidence: Path | None,
    current_evidence: Path | None,
    provider: str,
    save: bool,
    database_url: str | None,
    output: Path | None,
) -> None:
    """Generate RAG-based clinician + patient drafts from an alert."""
    alert = _load_alert(alert_id, alert_json, database_url)
    baseline = _load_evidence(baseline_evidence)
    current = _load_evidence(current_evidence)

    draft = generate_communication_draft(
        alert,
        baseline=baseline,
        current=current,
        provider=provider,
    )

    click.echo(f"Draft {draft.draft_id} (provider: {draft.llm_provider})")
    click.echo(f"Guardrails: {'PASSED' if draft.guardrail_passed else 'FAILED'}")
    if draft.guardrail_warnings:
        for w in draft.guardrail_warnings:
            click.echo(f"  ! {w}")

    click.echo("\n--- Clinician draft ---")
    click.echo(draft.clinician_draft)
    click.echo("\n--- Patient draft ---")
    click.echo(draft.patient_draft)

    if save:
        init_db(database_url)
        save_communication_draft(draft, database_url)
        click.echo("\nDraft saved (status: pending_review). Not sent to patient.")

    if output:
        output.write_text(draft.model_dump_json(indent=2))


@communicate_group.command("approve-draft")
@click.argument("draft_id")
@click.option("--actor", required=True, help="Reviewing clinician or GC")
@click.option("--edit-clinician", type=click.Path(path_type=Path), help="Edited clinician text file")
@click.option("--edit-patient", type=click.Path(path_type=Path), help="Edited patient text file")
@click.option("--database-url", envvar="DATABASE_URL")
def approve_draft_cmd(
    draft_id: str,
    actor: str,
    edit_clinician: Path | None,
    edit_patient: Path | None,
    database_url: str | None,
) -> None:
    """Approve a communication draft after review/edit. Does NOT send to patient."""
    init_db(database_url)
    edited_c = edit_clinician.read_text() if edit_clinician else None
    edited_p = edit_patient.read_text() if edit_patient else None
    draft = update_draft_review(
        draft_id,
        status=DraftStatus.APPROVED,
        actor=actor,
        edited_clinician=edited_c,
        edited_patient=edited_p,
        database_url=database_url,
    )
    if draft is None:
        raise click.ClickException(f"Draft not found: {draft_id}")
    click.echo(f"Draft {draft_id} approved by {actor}.")
    click.echo("No patient communication sent — explicit send step required (Phase 6).")


@communicate_group.command("eval")
@click.argument("draft_id")
@click.option("--reviewer", required=True)
@click.option(
    "--rating",
    required=True,
    type=click.Choice([r.value for r in EvalRating]),
)
@click.option("--notes", default="")
@click.option("--unsupported-claim", multiple=True)
@click.option("--database-url", envvar="DATABASE_URL")
def eval_cmd(
    draft_id: str,
    reviewer: str,
    rating: str,
    notes: str,
    unsupported_claim: tuple[str, ...],
    database_url: str | None,
) -> None:
    """Record clinical advisor evaluation of a draft."""
    init_db(database_url)
    if get_draft_by_id(draft_id, database_url) is None:
        raise click.ClickException(f"Draft not found: {draft_id}")

    evaluation = record_evaluation(
        draft_id,
        reviewer,
        EvalRating(rating),
        notes=notes or None,
        unsupported_claims=list(unsupported_claim),
    )
    save_evaluation(evaluation, database_url)

    all_evals = list_evaluations(draft_id=draft_id, database_url=database_url)
    metrics = compute_metrics(all_evals)
    click.echo(f"Eval recorded: {evaluation.eval_id}")
    click.echo(f"Approval rate: {metrics.approval_rate:.0%} ({metrics.total} evals)")
    click.echo(f"Phase 5 exit met: {meets_phase5_exit_criterion(metrics)}")


def _load_alert(
    alert_id: str | None,
    alert_json: Path | None,
    database_url: str | None,
) -> ClinicianAlert:
    if alert_json:
        return ClinicianAlert.model_validate_json(alert_json.read_text())
    if alert_id:
        init_db(database_url)
        alert = get_alert_by_id(alert_id, database_url)
        if alert:
            return alert
        raise click.ClickException(f"Alert not found: {alert_id}")
    raise click.UsageError("Provide --alert-id or --alert-json")


def _load_evidence(path: Path | None) -> VariantEvidenceBundle | None:
    if path is None:
        return None
    data = json.loads(path.read_text())
    if isinstance(data, list):
        return VariantEvidenceBundle.model_validate(data[0])
    return VariantEvidenceBundle.model_validate(data)
