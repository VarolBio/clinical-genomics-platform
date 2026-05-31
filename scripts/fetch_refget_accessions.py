#!/usr/bin/env python3
"""Fetch GRCh38/GRCh37 refget accessions from public seqrepo and print Python dict."""

from __future__ import annotations

import json
import sys

import httpx

SEQREPO_BASE = "https://services.ga4gh.org/drs/seqrepo/1/metadata"
CHROMS = [str(i) for i in range(1, 23)] + ["X", "Y", "MT"]


def fetch_map(assembly: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for chrom in CHROMS:
        url = f"{SEQREPO_BASE}/{assembly}:{chrom}"
        response = httpx.get(url, timeout=60)
        response.raise_for_status()
        aliases = response.json().get("aliases", [])
        ga4gh = next(a for a in aliases if a.startswith("ga4gh:SQ."))
        result[chrom] = ga4gh.removeprefix("ga4gh:")
    return result


def main() -> None:
    builds = sys.argv[1:] or ["GRCh38", "GRCh37"]
    output: dict[str, dict[str, str]] = {}
    for build in builds:
        output[build] = fetch_map(build)
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
