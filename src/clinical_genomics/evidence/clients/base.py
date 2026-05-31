"""Shared HTTP helpers for evidence clients."""

from __future__ import annotations

import httpx

DEFAULT_TIMEOUT = 30.0


def build_client(timeout: float = DEFAULT_TIMEOUT) -> httpx.Client:
    return httpx.Client(
        timeout=timeout,
        headers={"User-Agent": "clinical-genomics-platform/0.1.0"},
        follow_redirects=True,
    )
