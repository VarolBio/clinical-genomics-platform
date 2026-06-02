"""ClinVar lookup via NCBI E-utilities (live, GRCh38 coordinate search)."""

from __future__ import annotations

from datetime import UTC, datetime

import httpx

from clinical_genomics.evidence.clients.base import build_client
from clinical_genomics.evidence.models import ClinVarAnnotation, ClinVarAssertion
from clinical_genomics.models import GenomeBuild, VariantRecord

ESEARCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
ESUMMARY_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"


def fetch_clinvar_via_eutils(
    variant: VariantRecord,
    *,
    client: httpx.Client | None = None,
) -> ClinVarAnnotation | None:
    """Search ClinVar by GRCh38 coordinates and return the best-matching assertion."""
    if variant.genome_build != GenomeBuild.GRCH38:
        return None

    owns_client = client is None
    http = client or build_client()
    try:
        def _get_with_retry(url: str, *, params: dict, attempts: int = 3) -> httpx.Response:
            last: Exception | None = None
            for _ in range(attempts):
                try:
                    r = http.get(url, params=params)
                    r.raise_for_status()
                    return r
                except httpx.HTTPError as exc:
                    last = exc
            raise last or httpx.HTTPError("ClinVar eutils request failed")

        def _esearch(term: str) -> list[str]:
            r = _get_with_retry(
                ESEARCH_URL,
                params={"db": "clinvar", "term": term, "retmax": 25, "retmode": "json"},
            )
            return r.json().get("esearchresult", {}).get("idlist") or []

        # First try exact position; if empty or overly strict (indel normalization differences),
        # expand to a small window around the coordinate.
        term_exact = f"{variant.chrom}[chr] AND {variant.pos}[chrpos38]"
        ids = _esearch(term_exact)
        if not ids:
            lo = max(1, variant.pos - 5)
            hi = variant.pos + 5
            term_window = f"{variant.chrom}[chr] AND {lo}:{hi}[chrpos38]"
            ids = _esearch(term_window)
            if not ids:
                return None

        summary = _get_with_retry(ESUMMARY_URL, params={"db": "clinvar", "id": ",".join(ids), "retmode": "json"})
        result = summary.json().get("result", {})

        assertions: list[ClinVarAssertion] = []
        variation_id: str | None = None
        raw_entries: list[dict] = []

        for uid in ids:
            entry = result.get(uid)
            if not entry or not isinstance(entry, dict):
                continue
            if not _coords_match(entry, variant):
                continue
            raw_entries.append(entry)
            variation_id = entry.get("accession") or entry.get("accession_version") or variation_id
            gc = entry.get("germline_classification") or {}
            sig = gc.get("description") or entry.get("clinical_significance")
            if sig:
                assertions.append(
                    ClinVarAssertion(
                        rcv_accession=entry.get("accession"),
                        clinical_significance=str(sig),
                        review_status=gc.get("review_status"),
                        last_evaluated=gc.get("last_evaluated"),
                        condition=_trait_name(entry),
                    )
                )

        if not assertions:
            # If we searched exact, fall back to windowed search once more.
            if term_exact in locals() and term_exact == f"{variant.chrom}[chr] AND {variant.pos}[chrpos38]":
                lo = max(1, variant.pos - 5)
                hi = variant.pos + 5
                ids2 = _esearch(f"{variant.chrom}[chr] AND {lo}:{hi}[chrpos38]")
                if ids2 and ids2 != ids:
                    # Re-run summary once (no recursion).
                    summary2 = http.get(
                        ESUMMARY_URL,
                        params={"db": "clinvar", "id": ",".join(ids2), "retmode": "json"},
                    )
                    summary2.raise_for_status()
                    result2 = summary2.json().get("result", {})
                    for uid in ids2:
                        entry = result2.get(uid)
                        if not entry or not isinstance(entry, dict):
                            continue
                        if not _coords_match(entry, variant):
                            continue
                        gc = entry.get("germline_classification") or {}
                        sig = gc.get("description") or entry.get("clinical_significance")
                        if sig:
                            assertions.append(
                                ClinVarAssertion(
                                    rcv_accession=entry.get("accession"),
                                    clinical_significance=str(sig),
                                    review_status=gc.get("review_status"),
                                    last_evaluated=gc.get("last_evaluated"),
                                    condition=_trait_name(entry),
                                )
                            )
                    if assertions:
                        return ClinVarAnnotation(
                            fetched_at=datetime.now(UTC),
                            variation_id=variation_id,
                            assertions=assertions,
                            raw={"eutils": raw_entries, "eutils_windowed": True},
                        )
            return None

        return ClinVarAnnotation(
            fetched_at=datetime.now(UTC),
            variation_id=variation_id,
            assertions=assertions,
            raw={"eutils": raw_entries},
        )
    except httpx.HTTPError:
        return None
    finally:
        if owns_client:
            http.close()


def _coords_match(entry: dict, variant: VariantRecord) -> bool:
    for vs in entry.get("variation_set") or []:
        for loc in vs.get("variation_loc") or []:
            if loc.get("assembly_name") != "GRCh38":
                continue
            try:
                start = int(loc.get("start") or 0)
                stop = int(loc.get("stop") or start)
            except (TypeError, ValueError):
                continue
            if start <= variant.pos <= stop:
                return True
    return False


def _trait_name(entry: dict) -> str | None:
    gc = entry.get("germline_classification") or {}
    traits = gc.get("trait_set") or []
    if traits and isinstance(traits[0], dict):
        return traits[0].get("trait_name")
    return None
