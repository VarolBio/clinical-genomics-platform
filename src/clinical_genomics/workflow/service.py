"""Clinician workflow orchestration — human-in-the-loop end to end."""

from __future__ import annotations

import json
import uuid

from clinical_genomics.communication.generator import generate_communication_draft
from clinical_genomics.communication.models import CommunicationDraft, DraftStatus
from clinical_genomics.evidence.models import VariantEvidenceBundle
from clinical_genomics.monitor.models import AlertStatus, ClinicianAlert
from clinical_genomics.registry import db as registry
from clinical_genomics.workflow.audit import log_audit
from clinical_genomics.workflow.models import (
    AuditEvent,
    CaseWorkflowDetail,
    PatientSendRecord,
    ReviewQueueItem,
    StructuredOutcome,
    WorkflowStage,
)


class WorkflowError(Exception):
    """Workflow rule violation (e.g. send without approval)."""


def get_review_queue(database_url: str | None = None) -> list[ReviewQueueItem]:
    session = registry.get_session(database_url)
    try:
        alert_rows = (
            session.query(registry.ReclassificationAlertRow)
            .order_by(registry.ReclassificationAlertRow.created_at.desc())
            .all()
        )
        items: list[ReviewQueueItem] = []
        for row in alert_rows:
            alert = ClinicianAlert.model_validate_json(row.alert_json)
            draft_row = (
                session.query(registry.CommunicationDraftRow)
                .filter(registry.CommunicationDraftRow.alert_id == row.alert_id)
                .order_by(registry.CommunicationDraftRow.created_at.desc())
                .first()
            )
            stage = _resolve_stage(row.status, draft_row.status if draft_row else None)
            event = alert.event
            items.append(
                ReviewQueueItem(
                    alert_id=alert.alert_id,
                    case_id=event.case_id,
                    subject_id=event.subject_id,
                    vrs_id=event.vrs_id,
                    gene_symbol=event.gene_symbol,
                    priority=alert.priority.value,
                    stage=stage,
                    alert_status=row.status,
                    draft_id=draft_row.draft_id if draft_row else None,
                    draft_status=draft_row.status if draft_row else None,
                    created_at=row.created_at,
                    variant_label=f"{event.chrom}:{event.pos} {event.ref}>{event.alt}",
                )
            )
        return items
    finally:
        session.close()


def get_case_detail(
    alert_id: str,
    *,
    actor: str | None = None,
    database_url: str | None = None,
) -> CaseWorkflowDetail | None:
    session = registry.get_session(database_url)
    try:
        row = session.get(registry.ReclassificationAlertRow, alert_id)
        if row is None:
            return None
        vrs_id = row.vrs_id
        log_audit(session, "viewed", actor=actor, alert_id=alert_id, case_id=row.case_id)
        session.commit()
    finally:
        session.close()

    alert = registry.get_alert_by_id(alert_id, database_url)
    if alert is None:
        return None

    draft = _latest_draft_for_alert(alert_id, database_url)
    baseline, current = _evidence_pair(vrs_id, database_url)

    session = registry.get_session(database_url)
    try:
        db_row = session.get(registry.ReclassificationAlertRow, alert_id)
        draft_row = (
            session.query(registry.CommunicationDraftRow)
            .filter(registry.CommunicationDraftRow.alert_id == alert_id)
            .order_by(registry.CommunicationDraftRow.created_at.desc())
            .first()
        )
        stage = _resolve_stage(db_row.status, draft_row.status if draft_row else None)  # type: ignore[union-attr]
    finally:
        session.close()

    return CaseWorkflowDetail(
        alert=alert,
        stage=stage,
        baseline_evidence=baseline,
        current_evidence=current,
        draft=draft,
        audit_trail=list_audit_trail(alert_id=alert_id, database_url=database_url),
    )


def _evidence_pair(vrs_id: str, database_url: str | None) -> tuple[VariantEvidenceBundle | None, VariantEvidenceBundle | None]:
    session = registry.get_session(database_url)
    try:
        rows = (
            session.query(registry.EvidenceSnapshotRow)
            .filter(registry.EvidenceSnapshotRow.vrs_id == vrs_id)
            .order_by(registry.EvidenceSnapshotRow.created_at.asc())
            .all()
        )
        if not rows:
            return None, None
        baseline = VariantEvidenceBundle.model_validate_json(rows[0].evidence_json)
        current = VariantEvidenceBundle.model_validate_json(rows[-1].evidence_json)
        return baseline, current
    finally:
        session.close()


def _latest_draft_for_alert(alert_id: str, database_url: str | None) -> CommunicationDraft | None:
    session = registry.get_session(database_url)
    try:
        row = (
            session.query(registry.CommunicationDraftRow)
            .filter(registry.CommunicationDraftRow.alert_id == alert_id)
            .order_by(registry.CommunicationDraftRow.created_at.desc())
            .first()
        )
        if row is None:
            return None
        return CommunicationDraft.model_validate_json(row.draft_json)
    finally:
        session.close()


def approve_alert(alert_id: str, actor: str, database_url: str | None = None) -> ClinicianAlert:
    result = registry.update_alert_status(alert_id, AlertStatus.APPROVED, actor=actor, database_url=database_url)
    if result is None:
        raise WorkflowError(f"Alert not found: {alert_id}")
    session = registry.get_session(database_url)
    try:
        log_audit(session, "alert_approved", actor=actor, alert_id=alert_id, case_id=result.event.case_id)
        session.commit()
    finally:
        session.close()
    return result


def reject_alert(
    alert_id: str,
    actor: str,
    *,
    reason: str | None = None,
    database_url: str | None = None,
) -> None:
    row = registry.get_alert_by_id(alert_id, database_url)
    if row is None:
        raise WorkflowError(f"Alert not found: {alert_id}")
    registry.update_alert_status(alert_id, AlertStatus.REJECTED, actor=actor, database_url=database_url)
    session = registry.get_session(database_url)
    try:
        log_audit(
            session,
            "alert_rejected",
            actor=actor,
            alert_id=alert_id,
            case_id=row.event.case_id,
            detail={"reason": reason},
        )
        session.commit()
    finally:
        session.close()


def edit_and_approve_draft(
    draft_id: str,
    actor: str,
    *,
    clinician_text: str | None = None,
    patient_text: str | None = None,
    database_url: str | None = None,
) -> CommunicationDraft:
    draft = registry.get_draft_by_id(draft_id, database_url)
    if draft is None:
        raise WorkflowError(f"Draft not found: {draft_id}")

    alert = registry.get_alert_by_id(draft.alert_id, database_url)
    if alert is None:
        raise WorkflowError(f"Alert not found for draft: {draft_id}")
    if alert.status != AlertStatus.APPROVED:
        raise WorkflowError(
            f"Alert must be approved before draft approval (current: {alert.status.value}). "
            "Approve the alert first — approving a draft is not the same as approving the alert."
        )
    if not draft.guardrail_passed:
        raise WorkflowError(
            "Draft failed guardrail checks. Edit and regenerate, or reject. "
            "Guardrail bypass is not allowed in the review workflow."
        )

    if clinician_text or patient_text:
        session = registry.get_session(database_url)
        try:
            log_audit(
                session,
                "draft_edited",
                actor=actor,
                alert_id=draft.alert_id,
                draft_id=draft_id,
                detail={"clinician_edited": bool(clinician_text), "patient_edited": bool(patient_text)},
            )
            session.commit()
        finally:
            session.close()

    approved = registry.update_draft_review(
        draft_id,
        status=DraftStatus.APPROVED,
        actor=actor,
        edited_clinician=clinician_text,
        edited_patient=patient_text,
        database_url=database_url,
    )
    if approved is None:
        raise WorkflowError(f"Failed to approve draft: {draft_id}")
    return approved


def reject_draft(
    draft_id: str,
    actor: str,
    *,
    reason: str | None = None,
    database_url: str | None = None,
) -> CommunicationDraft:
    draft = registry.update_draft_review(
        draft_id, status=DraftStatus.REJECTED, actor=actor, database_url=database_url
    )
    if draft is None:
        raise WorkflowError(f"Draft not found: {draft_id}")
    session = registry.get_session(database_url)
    try:
        log_audit(
            session,
            "draft_rejected",
            actor=actor,
            alert_id=draft.alert_id,
            draft_id=draft_id,
            detail={"reason": reason},
        )
        session.commit()
    finally:
        session.close()
    return draft


def send_to_patient(
    draft_id: str,
    actor: str,
    *,
    delivery_method: str = "secure_portal",
    confirm: bool = False,
    database_url: str | None = None,
) -> PatientSendRecord:
    """Explicit send gate — draft must be approved; requires confirm flag."""
    if not confirm:
        raise WorkflowError(
            "Send requires explicit confirmation. This action is logged and cannot be undone."
        )

    draft = registry.get_draft_by_id(draft_id, database_url)
    if draft is None:
        raise WorkflowError(f"Draft not found: {draft_id}")
    if draft.status != DraftStatus.APPROVED:
        raise WorkflowError(
            f"Draft must be approved before send (current: {draft.status.value}). "
            "Human review gate cannot be bypassed."
        )

    alert = registry.get_alert_by_id(draft.alert_id, database_url)
    if alert is None:
        raise WorkflowError(f"Alert not found for draft: {draft_id}")
    if alert.status not in {AlertStatus.APPROVED, AlertStatus.SENT}:
        raise WorkflowError(
            f"Alert must be approved before patient send (current: {alert.status.value})."
        )
    if alert.status == AlertStatus.SENT:
        raise WorkflowError("Alert already marked sent.")

    patient_message = draft.edited_patient_draft or draft.patient_draft
    send = PatientSendRecord(
        send_id=str(uuid.uuid4()),
        draft_id=draft_id,
        alert_id=draft.alert_id,
        case_id=alert.event.case_id if alert else None,
        subject_id=alert.event.subject_id if alert else None,
        sent_by=actor,
        delivery_method=delivery_method,
        patient_message=patient_message,
    )

    session = registry.get_session(database_url)
    try:
        session.add(
            registry.PatientSendRow(
                send_id=send.send_id,
                draft_id=send.draft_id,
                alert_id=send.alert_id,
                case_id=send.case_id,
                subject_id=send.subject_id,
                sent_by=send.sent_by,
                delivery_method=send.delivery_method,
                message_text=send.patient_message,
                sent_at=send.sent_at,
            )
        )
        log_audit(
            session,
            "sent_to_patient",
            actor=actor,
            alert_id=draft.alert_id,
            draft_id=draft_id,
            case_id=send.case_id,
            detail={"delivery_method": delivery_method, "send_id": send.send_id},
        )
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

    registry.update_draft_review(draft_id, status=DraftStatus.SENT, actor=actor, database_url=database_url)
    registry.update_alert_status(draft.alert_id, AlertStatus.SENT, actor=actor, database_url=database_url)
    return send


def record_outcome(outcome: StructuredOutcome, database_url: str | None = None) -> StructuredOutcome:
    session = registry.get_session(database_url)
    try:
        session.add(
            registry.StructuredOutcomeRow(
                outcome_id=outcome.outcome_id,
                case_id=outcome.case_id,
                alert_id=outcome.alert_id,
                patient_recontacted=outcome.patient_recontacted,
                recontact_method=outcome.recontact_method,
                clinical_action_taken=outcome.clinical_action_taken,
                notes=outcome.notes,
                recorded_by=outcome.recorded_by,
                recorded_at=outcome.recorded_at,
                outcome_json=outcome.model_dump_json(),
            )
        )
        log_audit(
            session,
            "outcome_recorded",
            actor=outcome.recorded_by,
            alert_id=outcome.alert_id,
            case_id=outcome.case_id,
            detail={"patient_recontacted": outcome.patient_recontacted},
        )
        session.commit()
        return outcome
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def list_audit_trail(
    *,
    alert_id: str | None = None,
    case_id: str | None = None,
    database_url: str | None = None,
) -> list[AuditEvent]:
    session = registry.get_session(database_url)
    try:
        query = session.query(registry.WorkflowAuditRow)
        if alert_id:
            query = query.filter(registry.WorkflowAuditRow.alert_id == alert_id)
        if case_id:
            query = query.filter(registry.WorkflowAuditRow.case_id == case_id)
        rows = query.order_by(registry.WorkflowAuditRow.created_at.asc()).all()

        events: list[AuditEvent] = []
        for row in rows:
            detail = json.loads(row.detail_json) if row.detail_json else None
            events.append(
                AuditEvent(
                    event_id=row.id,
                    action=row.action,
                    actor=row.actor,
                    alert_id=row.alert_id,
                    draft_id=row.draft_id,
                    case_id=row.case_id,
                    detail=detail,
                    created_at=row.created_at,
                )
            )

        if alert_id:
            legacy = (
                session.query(registry.AlertAuditRow)
                .filter(registry.AlertAuditRow.alert_id == alert_id)
                .order_by(registry.AlertAuditRow.created_at.asc())
                .all()
            )
            for row in legacy:
                detail = json.loads(row.detail_json) if row.detail_json else None
                events.append(
                    AuditEvent(
                        event_id=row.id,
                        action=row.action,
                        actor=row.actor,
                        alert_id=row.alert_id,
                        detail=detail,
                        created_at=row.created_at,
                    )
                )

        events.sort(key=lambda e: e.created_at)
        return events
    finally:
        session.close()


def clear_review_queue(database_url: str | None = None) -> dict[str, int]:
    """Clear all review-queue cases (alerts, drafts, audit). Variant registry is kept."""
    return registry.clear_review_queue(database_url)


def generate_draft_for_alert(
    alert_id: str,
    actor: str,
    database_url: str | None = None,
) -> CommunicationDraft:
    """Generate and save a communication draft for an alert (template LLM in dev)."""
    alert = registry.get_alert_by_id(alert_id, database_url)
    if alert is None:
        raise WorkflowError(f"Alert not found: {alert_id}")
    if alert.status == AlertStatus.REJECTED:
        raise WorkflowError("Cannot draft a rejected alert")
    existing = _latest_draft_for_alert(alert_id, database_url)
    if existing is not None and existing.status != DraftStatus.REJECTED:
        raise WorkflowError("A draft already exists for this alert")

    baseline, current = _evidence_pair(alert.event.vrs_id, database_url)
    draft = generate_communication_draft(
        alert,
        baseline=baseline,
        current=current,
        provider="template",
    )
    registry.save_communication_draft(draft, database_url)

    session = registry.get_session(database_url)
    try:
        log_audit(
            session,
            "communication_draft_generated",
            actor=actor,
            alert_id=alert_id,
            draft_id=draft.draft_id,
            case_id=alert.event.case_id,
            detail={"provider": draft.llm_provider, "guardrail_passed": draft.guardrail_passed},
        )
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

    return draft


def _resolve_stage(alert_status: str, draft_status: str | None) -> WorkflowStage:
    if alert_status == AlertStatus.REJECTED.value:
        return WorkflowStage.CLOSED
    if alert_status == AlertStatus.SENT.value:
        return WorkflowStage.SENT
    if draft_status == DraftStatus.SENT.value:
        return WorkflowStage.SENT
    if draft_status == DraftStatus.APPROVED.value:
        return WorkflowStage.DRAFT_APPROVED
    if draft_status in {DraftStatus.PENDING_REVIEW.value, DraftStatus.DRAFT.value}:
        return WorkflowStage.DRAFT_PENDING
    if alert_status == AlertStatus.APPROVED.value:
        return WorkflowStage.DRAFT_PENDING
    return WorkflowStage.ALERT_PENDING
