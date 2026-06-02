# Project Status — v0.5.0 → Pilot-Ready

**Last updated:** 2026-05-31  
**Execution guide:** `v0.5-execution-guide-for-ai.md` (Priority 0–4)

---

## Priority checklist

| Priority | Title | Status | Artifact |
|----------|-------|--------|----------|
| **P0** | Characterize existing validation | **Done** | [`validation_audit.md`](validation_audit.md) |
| **P1** | Fix variant normalization & matching | **Done** (see [`docs/normalization_inventory.md`](docs/normalization_inventory.md)) | Tests: `tests/test_normalization_p1.py` |
| **P2** | Retrospective study on public ClinVar archives | **Done** | [`retrospective_validation/`](retrospective_validation/) — `cgplatform monitor archive-study` |
| **P3** | Partner-readiness packet | **Done** | [`partner_readiness/`](partner_readiness/) |
| **P4** | Production infra, auth, real patient pipeline | **Deferred** (per guide) | — |

---

## What is proven vs assumed (today)

### Proven (with evidence)

- End-to-end demo workflow: ingest → monitor → alert → UI review → draft → explicit send → audit (`cgplatform serve`, 35 automated tests passing).
- Monitor fires on **injected VUS → live pathogenic/LP** scenarios for BRCA1, TP53, PMS2 SNVs in the curated set.
- Monitor stays silent on **6 unchanged-tier negative controls** and **1 actionability threshold control** in the same set (see validation audit).
- Human gate: approve ≠ send; audit events logged.
- Demo seed: `--seed-registry` loads variants and creates review-queue alerts after registry reset.
- **Archive study:** 112-case offline replay — 100% sensitivity/specificity on truth set ([`retrospective_validation/report.md`](retrospective_validation/report.md)).
- **Partner packet:** results one-pager, pilot proposal, privacy posture, CDS positioning ([`partner_readiness/`](partner_readiness/)).
- **GIAB HG002 benchmark (Test A):** 1,043 hereditary-cancer-panel variants in GIAB high-confidence regions — 100% VRS normalization (872 SNV, 78 ins, 93 del), 0 silent drops ([`GIAB_TEST_REPORT.md`](GIAB_TEST_REPORT.md)).

### Assumed / not yet proven

- **Independent ClinVar VCF release diffs** at production scale (archive study uses curated + synthetic replay on real loci).
- **Indel reclassification monitoring** in live registry (GIAB proves VRS on indels; T05 reclass path still uses documented fallback).
- **Exhaustive GIAB scale run** — Test B capped at 150k variants on laptop (~4M in full BED); install `bcftools` + remove cap for exhaustive run.
- **ClinVar match rate on benign GIAB sites** — many panel variants have no ClinVar entry (expected for benchmark genome); not a normalization failure.
- **MLH1 live queue behavior** — live ClinVar often empty; T14 passes via fallback only.
- **Production readiness** — SQLite, no auth, no HIPAA, send is log-only (intentionally deferred).

---

## Demo vs production (honest labels)

| Component | Label |
|-----------|--------|
| `--seed-registry` cases | **Demo seed** — not patient data |
| Injected baselines in validation | **Synthetic historical replay** (except T01 documented arc) |
| LLM drafts | **Template stub** — not validated clinical writing |
| Send to patient | **Log only** — manual delivery required |
| Review UI “Clear all cases” | **Dev/demo control** |

---

## Recommended next action

**Find a pilot partner** and run Phase 1a shadow replay (see [`partner_readiness/02-pilot-proposal.md`](partner_readiness/02-pilot-proposal.md)). **Do not build Priority 4** (Postgres, auth, HIPAA production, EHR delivery) until partner requirements are known.

---

*Update this file at the completion of each Priority.*
