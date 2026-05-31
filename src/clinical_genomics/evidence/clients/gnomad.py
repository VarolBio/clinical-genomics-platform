"""gnomAD REST client for population allele frequencies."""

from __future__ import annotations

from datetime import UTC, datetime

import httpx

from clinical_genomics.evidence.clients.base import build_client
from clinical_genomics.evidence.models import GnomadFrequency
from clinical_genomics.models import VariantRecord

GNOMAD_V2_URL = "https://gnomad.broadinstitute.org/api/v2/variants/{variant_id}"
GNOMAD_V4_URL = "https://gnomad.broadinstitute.org/api/v4/variant"


def _gnomad_variant_id(variant: VariantRecord) -> str:
    ref = variant.ref if variant.ref != "-" else ""
    alt = variant.alt if variant.alt != "-" else ""
    return f"{variant.chrom}-{variant.pos}-{ref}-{alt}"


def fetch_gnomad_frequency(
    variant: VariantRecord,
    *,
    client: httpx.Client | None = None,
) -> GnomadFrequency | None:
    """Fetch gnomAD allele frequency; tries v4 then v2 API."""
    owns_client = client is None
    http = client or build_client()
    try:
        v4 = _fetch_gnomad_v4(http, variant)
        if v4 is not None:
            return v4
        return _fetch_gnomad_v2(http, variant)
    finally:
        if owns_client:
            http.close()


def _fetch_gnomad_v4(http: httpx.Client, variant: VariantRecord) -> GnomadFrequency | None:
    params = {
        "chromosome": variant.chrom,
        "pos": variant.pos,
        "ref": variant.ref if variant.ref != "-" else "",
        "alt": variant.alt if variant.alt != "-" else "",
        "dataset": "gnomad_r4",
    }
    try:
        response = http.get(GNOMAD_V4_URL, params=params)
        if response.status_code == 404:
            return None
        response.raise_for_status()
        data = response.json()
    except httpx.HTTPError:
        return None

    joint = (data.get("joint") or data.get("genome") or data) if isinstance(data, dict) else {}
    af = _first_float(joint, "af", "allele_frequency", "freq")
    return GnomadFrequency(
        fetched_at=datetime.now(UTC),
        allele_frequency=af,
        allele_frequency_exome=_first_float(data.get("exome") or {}, "af"),
        allele_frequency_genome=_first_float(data.get("genome") or {}, "af"),
        homozygote_count=_first_int(joint, "ac_hom", "homozygote_count"),
        dataset="gnomad_r4",
        url=str(response.url),
        raw=data if isinstance(data, dict) else {"response": data},
    )


def _fetch_gnomad_v2(http: httpx.Client, variant: VariantRecord) -> GnomadFrequency | None:
    variant_id = _gnomad_variant_id(variant)
    try:
        response = http.get(GNOMAD_V2_URL.format(variant_id=variant_id))
        if response.status_code == 404:
            return None
        response.raise_for_status()
        data = response.json()
    except httpx.HTTPError:
        return None

    exome = data.get("exome") or {}
    genome = data.get("genome") or {}
    af_exome = _first_float(exome, "af", "AF")
    af_genome = _first_float(genome, "af", "AF")
    af = af_exome if af_exome is not None else af_genome

    return GnomadFrequency(
        fetched_at=datetime.now(UTC),
        allele_frequency=af,
        allele_frequency_exome=af_exome,
        allele_frequency_genome=af_genome,
        homozygote_count=_first_int(exome, "homozygote_count") or _first_int(genome, "homozygote_count"),
        dataset="gnomad_r2.1.1",
        url=str(response.url),
        raw=data,
    )


def _first_float(data: dict, *keys: str) -> float | None:
    for key in keys:
        if key in data and data[key] is not None:
            try:
                return float(data[key])
            except (TypeError, ValueError):
                continue
    return None


def _first_int(data: dict, *keys: str) -> int | None:
    for key in keys:
        if key in data and data[key] is not None:
            try:
                return int(data[key])
            except (TypeError, ValueError):
                continue
    return None
