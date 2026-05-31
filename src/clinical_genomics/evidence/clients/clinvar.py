"""ClinVar annotation via NCBI Variation API and VEP colocated variants."""

from __future__ import annotations

from datetime import UTC, datetime

import httpx

from clinical_genomics.evidence.clients.base import build_client
from clinical_genomics.evidence.models import ClinVarAnnotation, ClinVarAssertion, VepAnnotation
from clinical_genomics.models import GenomeBuild, VariantRecord

NCBI_CLINVAR_URL = "https://api.ncbi.nlm.nih.gov/variation/v0/refs/{hgvs_g}/clinvar"


def _hgvs_g(variant: VariantRecord) -> str:
    ref = variant.ref if variant.ref != "-" else ""
    alt = variant.alt if variant.alt != "-" else ""
    return f"{variant.chrom}:g.{variant.pos}{ref}>{alt}"


def fetch_clinvar_annotation(
    variant: VariantRecord,
    *,
    vep: VepAnnotation | None = None,
    client: httpx.Client | None = None,
) -> ClinVarAnnotation:
    """Fetch ClinVar assertions from NCBI API, supplemented by VEP colocated variants."""
    owns_client = client is None
    http = client or build_client()
    assertions: list[ClinVarAssertion] = []
    raw: dict = {}
    variation_id: str | None = None

    try:
        if variant.genome_build == GenomeBuild.GRCH38:
            url = NCBI_CLINVAR_URL.format(hgvs_g=_hgvs_g(variant))
            try:
                response = http.get(url)
                if response.status_code == 200:
                    raw["ncbi"] = response.json()
                    assertions.extend(_parse_ncbi_clinvar(raw["ncbi"]))
                    variation_id = raw["ncbi"].get("variation_id")
            except httpx.HTTPError:
                pass

        if vep is not None:
            vep_assertions = _parse_vep_colocated(vep)
            assertions.extend(vep_assertions)
            raw["vep_colocated"] = vep.raw.get("colocated_variants", [])
    finally:
        if owns_client:
            http.close()

    # Deduplicate by RCV / significance combo
    seen: set[tuple[str | None, str | None]] = set()
    unique: list[ClinVarAssertion] = []
    for item in assertions:
        key = (item.rcv_accession, item.clinical_significance)
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)

    return ClinVarAnnotation(
        fetched_at=datetime.now(UTC),
        variation_id=variation_id,
        assertions=unique,
        raw=raw,
    )


def _parse_ncbi_clinvar(data: dict) -> list[ClinVarAssertion]:
    results: list[ClinVarAssertion] = []
    for entry in data.get("assertions") or data.get("germline_classification") or []:
        if isinstance(entry, dict):
            results.append(
                ClinVarAssertion(
                    rcv_accession=entry.get("accession") or entry.get("rcv"),
                    clinical_significance=_normalize_sig(
                        entry.get("clinical_significance") or entry.get("germline_classification")
                    ),
                    review_status=entry.get("review_status") or entry.get("review_status_description"),
                    condition=_extract_condition(entry),
                    last_evaluated=entry.get("last_evaluated") or entry.get("date_last_evaluated"),
                )
            )
    # Flat classification list format
    if not results and data.get("clinical_significance"):
        sigs = data["clinical_significance"]
        if isinstance(sigs, str):
            sigs = [sigs]
        for sig in sigs:
            results.append(ClinVarAssertion(clinical_significance=_normalize_sig(sig)))
    return results


def _parse_vep_colocated(vep: VepAnnotation) -> list[ClinVarAssertion]:
    results: list[ClinVarAssertion] = []
    for cv in vep.raw.get("colocated_variants") or []:
        if "clin_sig" not in cv and "clinical_significance" not in cv:
            continue
        sigs = cv.get("clin_sig") or cv.get("clinical_significance") or []
        if isinstance(sigs, str):
            sigs = [sigs]
        for sig in sigs:
            results.append(
                ClinVarAssertion(
                    rcv_accession=cv.get("id") if str(cv.get("id", "")).startswith("RCV") else None,
                    clinical_significance=_normalize_sig(sig),
                    review_status=_join_list(cv.get("clin_sig_review_status")),
                )
            )
    return results


def _normalize_sig(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, list):
        return _normalize_sig(value[0]) if value else None
    return str(value).replace("_", " ").strip()


def _extract_condition(entry: dict) -> str | None:
    traits = entry.get("traits") or entry.get("trait_set") or []
    if isinstance(traits, list) and traits:
        first = traits[0]
        if isinstance(first, dict):
            return first.get("trait_name") or first.get("name")
        return str(first)
    return entry.get("condition") or entry.get("title")


def _join_list(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, list):
        return "; ".join(str(v) for v in value)
    return str(value)
