"""Registry persistence layer."""

from clinical_genomics.registry.db import (
    get_latest_evidence,
    get_variant_by_vrs,
    init_db,
    list_pending_alerts,
    list_tracked_variants,
    save_alert,
    save_case,
    save_evidence_snapshot,
    save_monitor_run,
    update_alert_status,
)

__all__ = [
    "get_latest_evidence",
    "get_variant_by_vrs",
    "init_db",
    "list_pending_alerts",
    "list_tracked_variants",
    "save_alert",
    "save_case",
    "save_evidence_snapshot",
    "save_monitor_run",
    "update_alert_status",
]
