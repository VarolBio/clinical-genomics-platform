"""Immutable workflow audit logging."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy.orm import Session

from clinical_genomics.registry.db import WorkflowAuditRow


def log_audit(
    session: Session,
    action: str,
    *,
    actor: str | None = None,
    alert_id: str | None = None,
    draft_id: str | None = None,
    case_id: str | None = None,
    detail: dict[str, Any] | None = None,
) -> None:
    session.add(
        WorkflowAuditRow(
            action=action,
            actor=actor,
            alert_id=alert_id,
            draft_id=draft_id,
            case_id=case_id,
            detail_json=json.dumps(detail) if detail else None,
        )
    )
