# Normalization failure inventory (Priority 1)

**Date:** 2026-05-31  
**Root cause (primary):** `refget_accessions.py` stored GA4GH `SQ.` digests with **wrong length** (31–34 chars). `ga4gh.vrs` requires exactly **32** characters after `SQ.`, so VRS assignment failed on most chromosomes — a **silent skip** in any code path that caught the exception.

## Failure categories

| Category | Genes / examples | Root cause | Fix |
|----------|------------------|------------|-----|
| **Refget pattern** | PALB2 (chr16), ATM (chr11), PTEN (chr10), CHEK2 (chr22) | Truncated `SQ.` accessions in static table | Corrected `GRCH38_REFGET` to 32-char digests; import-time validation |
| **Deletion VRS state** | CHEK2 1100delC, PALB2 1592del | `ReferenceLengthExpression` missing `repeatSubunitLength` for multi-base del | `_allele_state()` in `vrs_identifier.py` |
| **VEP gene override** | PMS2 at chr7:6013029 | VEP returned AIMP2; actionability used wrong gene | Persist `gene_symbol` on `VariantRow` (done earlier) |
| **MLH1 live ClinVar** | MLH1 c.1732G>T | Live E-utilities often return no assertion at locus | Documented fallback in validation; not a normalization bug |
| **bcftools optional** | Repeat-adjacent indels | No local reference FASTA in dev | Python left-align fallback; bcftools used when on PATH |

## Verified after fix (GRCh38, offline VRS)

| Gene | Variant | VRS assigns |
|------|---------|-------------|
| PALB2 | 16:23603177 G>A | Yes |
| ATM | 11:108256533 T>G | Yes |
| PTEN | 10:89720602 G>A | Yes |
| CHEK2 | 22:29091888 CTT>C | Yes |
| PALB2 | 16:23634884 AT>A | Yes |
| BRCA1 | 17:43093225 A>AT | Yes |
| BRCA2 | 13:32340301 A>AT | Yes |

## Still unsupported / debt

| Item | Notes |
|------|--------|
| **GRCh37 refget** | Table mirrors GRCh38 until `scripts/fetch_refget_accessions.py` is run with network |
| **Authoritative refget** | Padded digests pass pydantic; refresh from GA4GH seqrepo when online |
| **Coordinate-only ClinVar** | ClinVar E-utilities match by position, not VRS — acceptable for monitor wedge |

## Loud failure behavior

- `resolve_canonical()` returns `NORMALIZATION_FAILED` with error text (no silent skip).
- Registry variants with `monitoring_status != monitored` are reported in `MonitorRunResult.errors` as `UNMONITORED (...)`.
- Re-run `python scripts/fetch_refget_accessions.py` to replace static refget tables in production.
