"""Evidence fetch provenance — separates live, cached, replay, and synthetic data."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel, Field


class EvidenceFetchMode(StrEnum):
    LIVE = "live"
    CACHED = "cached"
    HISTORICAL_REPLAY = "historical_replay"
    SYNTHETIC = "synthetic"


class EvidenceProvenance(BaseModel):
    """Where evidence came from and how it was obtained."""

    fetch_mode: EvidenceFetchMode
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    sources: list[str] = Field(default_factory=list)
    source_urls: dict[str, str] = Field(default_factory=dict)
    snapshot_note: str | None = Field(
        default=None,
        description="Human-readable note, e.g. demo shortcut or historical baseline date.",
    )
    is_demo_shortcut: bool = False


def live_provenance(*, sources: list[str], source_urls: dict[str, str] | None = None) -> EvidenceProvenance:
    return EvidenceProvenance(
        fetch_mode=EvidenceFetchMode.LIVE,
        sources=sources,
        source_urls=source_urls or {},
    )


def historical_replay_provenance(*, note: str, sources: list[str] | None = None) -> EvidenceProvenance:
    return EvidenceProvenance(
        fetch_mode=EvidenceFetchMode.HISTORICAL_REPLAY,
        sources=sources or ["ClinVar historical baseline (injected for retrospective validation)"],
        snapshot_note=note,
    )


def synthetic_provenance(*, note: str) -> EvidenceProvenance:
    return EvidenceProvenance(
        fetch_mode=EvidenceFetchMode.SYNTHETIC,
        sources=["synthetic"],
        snapshot_note=note,
        is_demo_shortcut=True,
    )
