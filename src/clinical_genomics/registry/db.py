"""PostgreSQL registry for cases, variants, evidence, and monitor alerts."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker

from clinical_genomics.config import settings, _normalize_sqlite_url
from clinical_genomics.communication.models import CommunicationDraft, DraftEvaluation, DraftStatus
from clinical_genomics.evidence.models import VariantEvidenceBundle
from clinical_genomics.models import GenomeBuild, PhenopacketCase, VariantRecord
from clinical_genomics.monitor.models import AlertStatus, ClinicianAlert, MonitorRunResult


class Base(DeclarativeBase):
    pass


class CaseRow(Base):
    __tablename__ = "cases"

    case_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    subject_id: Mapped[str] = mapped_column(String(64), index=True)
    lab_report_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    metadata_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))


class VariantRow(Base):
    __tablename__ = "variants"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.case_id"), index=True)
    vrs_id: Mapped[str] = mapped_column(String(256), index=True)
    chrom: Mapped[str] = mapped_column(String(8))
    pos: Mapped[int] = mapped_column(Integer)
    ref: Mapped[str] = mapped_column(String(512))
    alt: Mapped[str] = mapped_column(String(512))
    genome_build: Mapped[str] = mapped_column(String(16))
    source_vcf: Mapped[str | None] = mapped_column(String(512), nullable=True)
    gene_symbol: Mapped[str | None] = mapped_column(String(32), nullable=True)
    monitoring_status: Mapped[str] = mapped_column(String(32), default="monitored")
    normalization_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    case: Mapped[CaseRow] = relationship(back_populates="variants")


class EvidenceSnapshotRow(Base):
    __tablename__ = "evidence_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    vrs_id: Mapped[str] = mapped_column(String(256), index=True)
    case_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    evidence_json: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))


class MonitorRunRow(Base):
    __tablename__ = "monitor_runs"

    run_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    started_at: Mapped[datetime] = mapped_column(DateTime)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    variants_checked: Mapped[int] = mapped_column(Integer, default=0)
    changes_detected: Mapped[int] = mapped_column(Integer, default=0)
    alerts_created: Mapped[int] = mapped_column(Integer, default=0)
    log_only: Mapped[int] = mapped_column(Integer, default=0)
    result_json: Mapped[str | None] = mapped_column(Text, nullable=True)


class ReclassificationAlertRow(Base):
    __tablename__ = "reclassification_alerts"

    alert_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    run_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    vrs_id: Mapped[str] = mapped_column(String(256), index=True)
    case_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    subject_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    priority: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(32), default=AlertStatus.PENDING_REVIEW.value)
    alert_json: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    reviewed_by: Mapped[str | None] = mapped_column(String(128), nullable=True)


class AlertAuditRow(Base):
    """Immutable audit log for alert lifecycle (human-in-the-loop gate)."""

    __tablename__ = "alert_audit_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    alert_id: Mapped[str] = mapped_column(String(64), index=True)
    action: Mapped[str] = mapped_column(String(64))
    actor: Mapped[str | None] = mapped_column(String(128), nullable=True)
    detail_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))


class CommunicationDraftRow(Base):
    __tablename__ = "communication_drafts"

    draft_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    alert_id: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(32), default=DraftStatus.PENDING_REVIEW.value)
    draft_json: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    reviewed_by: Mapped[str | None] = mapped_column(String(128), nullable=True)


class CommunicationEvalRow(Base):
    __tablename__ = "communication_evals"

    eval_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    draft_id: Mapped[str] = mapped_column(String(64), index=True)
    reviewer: Mapped[str] = mapped_column(String(128))
    rating: Mapped[str] = mapped_column(String(32))
    eval_json: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))


class WorkflowAuditRow(Base):
    """Unified immutable audit log for all workflow actions."""

    __tablename__ = "workflow_audit_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    action: Mapped[str] = mapped_column(String(64), index=True)
    actor: Mapped[str | None] = mapped_column(String(128), nullable=True)
    alert_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    draft_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    case_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    detail_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))


class PatientSendRow(Base):
    __tablename__ = "patient_sends"

    send_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    draft_id: Mapped[str] = mapped_column(String(64), index=True)
    alert_id: Mapped[str] = mapped_column(String(64), index=True)
    case_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    subject_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    sent_by: Mapped[str] = mapped_column(String(128))
    delivery_method: Mapped[str] = mapped_column(String(64))
    message_text: Mapped[str] = mapped_column(Text)
    sent_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))


class StructuredOutcomeRow(Base):
    __tablename__ = "structured_outcomes"

    outcome_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    case_id: Mapped[str] = mapped_column(String(64), index=True)
    alert_id: Mapped[str] = mapped_column(String(64), index=True)
    patient_recontacted: Mapped[bool] = mapped_column(Boolean, default=False)
    recontact_method: Mapped[str | None] = mapped_column(String(64), nullable=True)
    clinical_action_taken: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    recorded_by: Mapped[str] = mapped_column(String(128))
    recorded_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))
    outcome_json: Mapped[str] = mapped_column(Text)


CaseRow.variants = relationship("VariantRow", back_populates="case", cascade="all, delete-orphan")  # type: ignore[attr-defined]


@dataclass
class TrackedVariantRow:
    vrs_id: str
    chrom: str
    pos: int
    ref: str
    alt: str
    genome_build: str
    case_id: str | None
    subject_id: str | None
    gene_symbol: str | None = None
    monitoring_status: str = "monitored"
    normalization_error: str | None = None


def get_engine(database_url: str | None = None):
    url = _normalize_sqlite_url(database_url or settings.database_url)
    return create_engine(url, future=True)


def init_db(database_url: str | None = None) -> None:
    engine = get_engine(database_url)
    Base.metadata.create_all(engine)
    _migrate_schema(engine)


def _migrate_schema(engine) -> None:
    """Lightweight SQLite migrations for dev databases created before schema updates."""
    if "sqlite" not in str(engine.url):
        return
    insp = inspect(engine)
    if not insp.has_table("variants"):
        return
    columns = {col["name"] for col in insp.get_columns("variants")}
    if "gene_symbol" not in columns:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE variants ADD COLUMN gene_symbol VARCHAR(32)"))
    if "monitoring_status" not in columns:
        with engine.begin() as conn:
            conn.execute(
                text("ALTER TABLE variants ADD COLUMN monitoring_status VARCHAR(32) DEFAULT 'monitored'")
            )
    if "normalization_error" not in columns:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE variants ADD COLUMN normalization_error TEXT"))


def get_session(database_url: str | None = None):
    engine = get_engine(database_url)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)()


def save_case(case: PhenopacketCase, database_url: str | None = None) -> None:
    """Persist a PhenopacketCase and its variants."""
    import json

    session = get_session(database_url)
    try:
        existing = session.get(CaseRow, case.case_id)
        if existing:
            session.query(VariantRow).filter(VariantRow.case_id == case.case_id).delete()
            session.delete(existing)
            session.flush()

        row = CaseRow(
            case_id=case.case_id,
            subject_id=case.subject_id,
            lab_report_id=case.lab_report_id,
            metadata_json=json.dumps(case.metadata),
            created_at=case.created_at,
        )
        session.add(row)
        for variant in case.variants:
            session.add(_variant_to_row(case.case_id, variant))
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def _variant_to_row(case_id: str, variant: VariantRecord) -> VariantRow:
    return VariantRow(
        case_id=case_id,
        vrs_id=variant.vrs_id,
        chrom=variant.chrom,
        pos=variant.pos,
        ref=variant.ref,
        alt=variant.alt,
        genome_build=variant.genome_build.value
        if isinstance(variant.genome_build, GenomeBuild)
        else str(variant.genome_build),
        source_vcf=variant.source_vcf,
        gene_symbol=variant.gene_symbol,
        monitoring_status=variant.monitoring_status,
        normalization_error=variant.normalization_error,
    )


def get_variant_by_vrs(vrs_id: str, database_url: str | None = None) -> VariantRow | None:
    session = get_session(database_url)
    try:
        return session.query(VariantRow).filter(VariantRow.vrs_id == vrs_id).first()
    finally:
        session.close()


def save_evidence_snapshot(
    bundle: VariantEvidenceBundle,
    *,
    case_id: str | None = None,
    database_url: str | None = None,
) -> None:
    """Persist a variant evidence bundle for audit and reclassification baseline."""
    import json

    session = get_session(database_url)
    try:
        row = EvidenceSnapshotRow(
            vrs_id=bundle.vrs_id,
            case_id=case_id,
            evidence_json=bundle.model_dump_json(),
            created_at=bundle.annotated_at,
        )
        session.add(row)
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_baseline_evidence(
    vrs_id: str,
    database_url: str | None = None,
) -> VariantEvidenceBundle | None:
    """Load the earliest evidence snapshot (sign-out baseline) for a variant."""
    session = get_session(database_url)
    try:
        row = (
            session.query(EvidenceSnapshotRow)
            .filter(EvidenceSnapshotRow.vrs_id == vrs_id)
            .order_by(EvidenceSnapshotRow.created_at.asc())
            .first()
        )
        if row is None:
            return None
        return VariantEvidenceBundle.model_validate_json(row.evidence_json)
    finally:
        session.close()


def get_latest_evidence(
    vrs_id: str,
    database_url: str | None = None,
) -> VariantEvidenceBundle | None:
    """Load the most recent evidence snapshot for a variant."""
    session = get_session(database_url)
    try:
        row = (
            session.query(EvidenceSnapshotRow)
            .filter(EvidenceSnapshotRow.vrs_id == vrs_id)
            .order_by(EvidenceSnapshotRow.created_at.desc())
            .first()
        )
        if row is None:
            return None
        return VariantEvidenceBundle.model_validate_json(row.evidence_json)
    finally:
        session.close()


def list_tracked_variants(database_url: str | None = None) -> list[TrackedVariantRow]:
    """List all variants in the registry with their case linkage."""
    session = get_session(database_url)
    try:
        rows = session.query(VariantRow).all()
        result: list[TrackedVariantRow] = []
        for row in rows:
            case = session.get(CaseRow, row.case_id)
            evidence_row = (
                session.query(EvidenceSnapshotRow)
                .filter(EvidenceSnapshotRow.vrs_id == row.vrs_id)
                .order_by(EvidenceSnapshotRow.created_at.desc())
                .first()
            )
            gene = row.gene_symbol
            if not gene and evidence_row:
                bundle = VariantEvidenceBundle.model_validate_json(evidence_row.evidence_json)
                if bundle.vep and bundle.vep.transcripts:
                    for tx in bundle.vep.transcripts:
                        if tx.gene_symbol:
                            gene = tx.gene_symbol
                            break
            result.append(
                TrackedVariantRow(
                    vrs_id=row.vrs_id,
                    chrom=row.chrom,
                    pos=row.pos,
                    ref=row.ref,
                    alt=row.alt,
                    genome_build=row.genome_build,
                    case_id=row.case_id,
                    subject_id=case.subject_id if case else None,
                    gene_symbol=gene,
                    monitoring_status=row.monitoring_status or "monitored",
                    normalization_error=row.normalization_error,
                )
            )
        return result
    finally:
        session.close()


def save_monitor_run(result: MonitorRunResult, database_url: str | None = None) -> None:
    session = get_session(database_url)
    try:
        row = MonitorRunRow(
            run_id=result.run_id,
            started_at=result.started_at,
            completed_at=result.completed_at,
            variants_checked=result.variants_checked,
            changes_detected=result.changes_detected,
            alerts_created=result.alerts_created,
            log_only=result.log_only,
            result_json=result.model_dump_json(),
        )
        session.add(row)
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def save_alert(
    alert: ClinicianAlert,
    *,
    run_id: str | None = None,
    database_url: str | None = None,
) -> None:
    session = get_session(database_url)
    try:
        row = ReclassificationAlertRow(
            alert_id=alert.alert_id,
            run_id=run_id,
            vrs_id=alert.event.vrs_id,
            case_id=alert.event.case_id,
            subject_id=alert.event.subject_id,
            priority=alert.priority.value,
            status=alert.status.value,
            alert_json=alert.model_dump_json(),
            created_at=alert.created_at,
        )
        session.add(row)
        _append_audit(session, alert.alert_id, "created", None, {"priority": alert.priority.value})
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def list_pending_alerts(database_url: str | None = None) -> list[ClinicianAlert]:
    session = get_session(database_url)
    try:
        rows = (
            session.query(ReclassificationAlertRow)
            .filter(ReclassificationAlertRow.status == AlertStatus.PENDING_REVIEW.value)
            .order_by(ReclassificationAlertRow.created_at.desc())
            .all()
        )
        return [ClinicianAlert.model_validate_json(r.alert_json) for r in rows]
    finally:
        session.close()


def update_alert_status(
    alert_id: str,
    status: AlertStatus,
    *,
    actor: str | None = None,
    database_url: str | None = None,
) -> ClinicianAlert | None:
    """Update alert status with immutable audit log (approve/reject gate)."""
    session = get_session(database_url)
    try:
        row = session.get(ReclassificationAlertRow, alert_id)
        if row is None:
            return None
        row.status = status.value
        row.reviewed_at = datetime.now(UTC)
        row.reviewed_by = actor
        alert = ClinicianAlert.model_validate_json(row.alert_json)
        alert.status = status
        row.alert_json = alert.model_dump_json()
        _append_audit(session, alert_id, status.value, actor, None)
        session.commit()
        return alert
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def _append_audit(session, alert_id: str, action: str, actor: str | None, detail: dict | None) -> None:
    import json

    session.add(
        AlertAuditRow(
            alert_id=alert_id,
            action=action,
            actor=actor,
            detail_json=json.dumps(detail) if detail else None,
        )
    )


def get_alert_by_id(alert_id: str, database_url: str | None = None) -> ClinicianAlert | None:
    session = get_session(database_url)
    try:
        row = session.get(ReclassificationAlertRow, alert_id)
        if row is None:
            return None
        return ClinicianAlert.model_validate_json(row.alert_json)
    finally:
        session.close()


def save_communication_draft(
    draft: CommunicationDraft,
    database_url: str | None = None,
) -> None:
    session = get_session(database_url)
    try:
        session.add(
            CommunicationDraftRow(
                draft_id=draft.draft_id,
                alert_id=draft.alert_id,
                status=draft.status.value,
                draft_json=draft.model_dump_json(),
                created_at=draft.created_at,
            )
        )
        _append_audit(
            session,
            draft.alert_id,
            "communication_draft_created",
            None,
            {"draft_id": draft.draft_id, "guardrail_passed": draft.guardrail_passed},
        )
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_draft_by_id(draft_id: str, database_url: str | None = None) -> CommunicationDraft | None:
    session = get_session(database_url)
    try:
        row = session.get(CommunicationDraftRow, draft_id)
        if row is None:
            return None
        return CommunicationDraft.model_validate_json(row.draft_json)
    finally:
        session.close()


def update_draft_review(
    draft_id: str,
    *,
    status: DraftStatus,
    actor: str,
    edited_clinician: str | None = None,
    edited_patient: str | None = None,
    database_url: str | None = None,
) -> CommunicationDraft | None:
    session = get_session(database_url)
    try:
        row = session.get(CommunicationDraftRow, draft_id)
        if row is None:
            return None
        draft = CommunicationDraft.model_validate_json(row.draft_json)
        draft.status = status
        draft.reviewed_at = datetime.now(UTC)
        draft.reviewed_by = actor
        if edited_clinician:
            draft.edited_clinician_draft = edited_clinician
        if edited_patient:
            draft.edited_patient_draft = edited_patient
        row.status = status.value
        row.reviewed_at = draft.reviewed_at
        row.reviewed_by = actor
        row.draft_json = draft.model_dump_json()
        _append_audit(
            session,
            draft.alert_id,
            f"communication_draft_{status.value}",
            actor,
            {"draft_id": draft_id},
        )
        session.commit()
        return draft
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def save_evaluation(
    evaluation: DraftEvaluation,
    database_url: str | None = None,
) -> None:
    session = get_session(database_url)
    try:
        session.add(
            CommunicationEvalRow(
                eval_id=evaluation.eval_id,
                draft_id=evaluation.draft_id,
                reviewer=evaluation.reviewer,
                rating=evaluation.rating.value,
                eval_json=evaluation.model_dump_json(),
                created_at=evaluation.created_at,
            )
        )
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def list_evaluations(
    draft_id: str | None = None,
    database_url: str | None = None,
) -> list[DraftEvaluation]:
    session = get_session(database_url)
    try:
        query = session.query(CommunicationEvalRow)
        if draft_id:
            query = query.filter(CommunicationEvalRow.draft_id == draft_id)
        rows = query.order_by(CommunicationEvalRow.created_at.desc()).all()
        return [DraftEvaluation.model_validate_json(r.eval_json) for r in rows]
    finally:
        session.close()


def reset_variant_registry(database_url: str | None = None) -> dict[str, int]:
    """Remove all cases, variants, and evidence snapshots (keeps monitor run history)."""
    session = get_session(database_url)
    counts: dict[str, int] = {}
    try:
        counts["evidence_snapshots"] = session.query(EvidenceSnapshotRow).delete(synchronize_session=False)
        counts["variants"] = session.query(VariantRow).delete(synchronize_session=False)
        counts["cases"] = session.query(CaseRow).delete(synchronize_session=False)
        session.commit()
        return counts
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def clear_review_queue(database_url: str | None = None) -> dict[str, int]:
    """Remove all alerts, drafts, sends, outcomes, and audit rows (keeps variant registry)."""
    session = get_session(database_url)
    counts: dict[str, int] = {}
    try:
        for label, model in (
            ("patient_sends", PatientSendRow),
            ("structured_outcomes", StructuredOutcomeRow),
            ("communication_evals", CommunicationEvalRow),
            ("communication_drafts", CommunicationDraftRow),
            ("workflow_audit", WorkflowAuditRow),
            ("alert_audit", AlertAuditRow),
            ("reclassification_alerts", ReclassificationAlertRow),
        ):
            counts[label] = session.query(model).delete(synchronize_session=False)
        session.commit()
        return counts
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
