"""End-to-end workflow tests using in-memory SQLite."""

import uuid

import pytest

from clinical_genomics.communication.generator import generate_communication_draft
from clinical_genomics.communication.models import DraftStatus
from clinical_genomics.evidence.models import TranscriptConsequence, VariantEvidenceBundle, VepAnnotation
from clinical_genomics.models import AcmgClassification, GenomeBuild
from clinical_genomics.monitor.alerts import build_clinician_alert
from clinical_genomics.monitor.models import (
    AlertPriority,
    ChangeDirection,
    ChangeSource,
    ClassificationChange,
    ReclassificationEvent,
)
from clinical_genomics.monitor.replay import make_bundle_with_clinvar
from clinical_genomics.registry.db import init_db, save_alert, save_communication_draft
from clinical_genomics.workflow.models import StructuredOutcome
from clinical_genomics.workflow.service import (
    WorkflowError,
    approve_alert,
    clear_review_queue,
    edit_and_approve_draft,
    generate_draft_for_alert,
    get_case_detail,
    get_review_queue,
    list_audit_trail,
    record_outcome,
    send_to_patient,
)


@pytest.fixture
def db_url(tmp_path):
    url = f"sqlite+pysqlite:///{tmp_path / 'test.db'}"
    init_db(url)
    return url


def _seed_alert_only(db_url: str) -> str:
    event = ReclassificationEvent(
        vrs_id="ga4gh:VA.wf",
        case_id="case-wf-1",
        subject_id="subj-wf-1",
        gene_symbol="BRCA1",
        chrom="17",
        pos=43094464,
        ref="G",
        alt="A",
        changes=[
            ClassificationChange(
                source=ChangeSource.CLINVAR,
                previous_tier=AcmgClassification.VUS,
                current_tier=AcmgClassification.PATHOGENIC,
                direction=ChangeDirection.TOWARD_PATHOGENIC,
                summary="VUS → Pathogenic",
                current_assertions=["Pathogenic"],
            )
        ],
    )
    alert = build_clinician_alert(event, AlertPriority.HIGH, "Actionable gene BRCA1")
    save_alert(alert, database_url=db_url)
    return alert.alert_id


def _seed_alert_and_draft(db_url: str) -> tuple[str, str]:
    alert_id = _seed_alert_only(db_url)
    alert = get_case_detail(alert_id, database_url=db_url).alert  # type: ignore[union-attr]

    template = VariantEvidenceBundle(
        vrs_id="ga4gh:VA.wf",
        chrom="17",
        pos=43094464,
        ref="G",
        alt="A",
        genome_build=GenomeBuild.GRCH38,
        vep=VepAnnotation(transcripts=[TranscriptConsequence(gene_symbol="BRCA1")]),
    )
    baseline = make_bundle_with_clinvar(template, "Uncertain significance")
    current = make_bundle_with_clinvar(template, "Pathogenic")
    draft = generate_communication_draft(alert, baseline=baseline, current=current, provider="template")
    save_communication_draft(draft, database_url=db_url)
    return alert.alert_id, draft.draft_id


def test_review_queue(db_url):
    _seed_alert_and_draft(db_url)
    queue = get_review_queue(db_url)
    assert len(queue) == 1
    assert queue[0].gene_symbol == "BRCA1"


def test_end_to_end_workflow_with_audit(db_url):
    alert_id, draft_id = _seed_alert_and_draft(db_url)

    approve_alert(alert_id, "GC Test", database_url=db_url)
    edit_and_approve_draft(
        draft_id,
        "GC Test",
        patient_text="Edited patient letter for review.",
        database_url=db_url,
    )

    with pytest.raises(WorkflowError, match="confirmation"):
        send_to_patient(draft_id, "GC Test", confirm=False, database_url=db_url)

    send = send_to_patient(draft_id, "GC Test", confirm=True, database_url=db_url)
    assert send.sent_by == "GC Test"

    outcome = StructuredOutcome(
        outcome_id=str(uuid.uuid4()),
        case_id="case-wf-1",
        alert_id=alert_id,
        patient_recontacted=True,
        recontact_method="phone",
        recorded_by="GC Test",
    )
    record_outcome(outcome, database_url=db_url)

    detail = get_case_detail(alert_id, actor="GC Test", database_url=db_url)
    assert detail is not None
    audit = list_audit_trail(alert_id=alert_id, database_url=db_url)
    actions = {e.action for e in audit}
    assert "viewed" in actions
    assert "sent_to_patient" in actions
    assert "outcome_recorded" in actions


def test_send_blocked_without_approval(db_url):
    alert_id, draft_id = _seed_alert_and_draft(db_url)
    with pytest.raises(WorkflowError, match="approved"):
        send_to_patient(draft_id, "GC Test", confirm=True, database_url=db_url)


def test_clear_review_queue(db_url):
    _seed_alert_and_draft(db_url)
    assert len(get_review_queue(db_url)) == 1
    counts = clear_review_queue(db_url)
    assert counts["reclassification_alerts"] == 1
    assert len(get_review_queue(db_url)) == 0


def test_generate_draft_for_alert(db_url):
    alert_id = _seed_alert_only(db_url)
    draft = generate_draft_for_alert(alert_id, "GC Test", database_url=db_url)
    assert draft.alert_id == alert_id
    detail = get_case_detail(alert_id, database_url=db_url)
    assert detail is not None
    assert detail.draft is not None
    assert detail.draft.draft_id == draft.draft_id
