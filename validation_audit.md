# Validation Audit — Priority 0 Characterization

**Date:** 2026-05-31  
**Scope:** The 15 curated trials in `data/clinvar_reclassifications.json` as exercised by `cgplatform monitor validate` (offline and `--seed-registry` live paths).  
**Purpose:** Establish what existing validation actually proves before building further (per execution guide Priority 0).  
**No trial definitions were changed in this audit.**

---

## Summary tallies

| Category | Count | Trial IDs |
|----------|------:|-----------|
| **Synthetic / hand-constructed positives** (injected VUS baseline → live or fallback pathogenic/LP current) | 7 | T03, T05, T07, T09, T10, T12, T14* |
| **Real historical positive (documented ClinVar arc, replayed via injection)** | 1 | T01 |
| **True negatives — unchanged tier** (baseline tier = current tier; monitor should stay silent) | 6 | T02, T04, T06, T08, T11, T13 |
| **Actionability threshold negative** (tier change present but gene not actionable) | 1 | T15 |

\* T14 (MLH1) uses **documented fallback** for current classification when live ClinVar returns no assertion; it does not prove live monitoring for MLH1.

**Expected-alert split:** 8 positives / 7 negatives (matches `expected_alert` flags in JSON).

---

## Characterization table

| ID | Trial name | Gene | HGVS (GRCh38) | VRS ID (prefix) | Baseline class. | Baseline date / source | Current class. (live or fallback) | Current source | Tier change? | Provenance | Expected alert |
|----|------------|------|---------------|-----------------|-----------------|------------------------|-----------------------------------|----------------|--------------|------------|----------------|
| T01 | BRCA1 c.3547A>T (Lys1183Ter) — VUS→Pathogenic | BRCA1 | `17:g.43091984A>T` | `ga4gh:VA._yA0VPcdCofOjtw…` | Uncertain significance | 2015-06-01; injected prior consensus (VCV004851990) | Pathogenic | Live ClinVar E-utilities | **Y** (VUS → P) | **Real historical arc, replayed via injection** | Yes |
| T02 | BRCA1 c.3547A>T — stable Pathogenic | BRCA1 | `17:g.43091984A>T` | `ga4gh:VA._yA0VPcdCofOjtw…` | Pathogenic | Not dated; test fixture | Pathogenic | Live ClinVar | **N** | **True negative (no change)** | No |
| T03 | BRCA1 c.5524C>T (Ala1708Glu) — VUS→Pathogenic | BRCA1 | `17:g.43071077C>T` | `ga4gh:VA.v68jEAw1DpvVLorh…` | Uncertain significance | Injected (2014 submission note) | Pathogenic | Live ClinVar | **Y** (VUS → P) | **Synthetic / hand-constructed** | Yes |
| T04 | BRCA1 c.5524C>T — stable Pathogenic | BRCA1 | `17:g.43071077C>T` | `ga4gh:VA.v68jEAw1DpvVLorh…` | Pathogenic | Test fixture | Pathogenic | Live ClinVar | **N** | **True negative (no change)** | No |
| T05 | BRCA1 sample indel — VUS→Likely pathogenic | BRCA1 | `17:g.43093225A>AT` | `ga4gh:VA.nBOS5HJ-tAVmcua…` | Uncertain significance | Injected | Likely pathogenic | **Documented fallback** if live empty | **Y** (VUS → LP) | **Synthetic; live path unverified** | Yes |
| T06 | BRCA2 c.5945G>A — stable VUS | BRCA2 | `13:g.32340300G>A` | `ga4gh:VA.b6F7UjIQoFnoc3J…` | Uncertain significance | Test fixture | Uncertain significance | Live ClinVar | **N** | **True negative (no change)** | No |
| T07 | TP53 c.524G>A (Arg175His) — VUS→Pathogenic | TP53 | `17:g.7674220G>A` | `ga4gh:VA.0M5B6NauC6oH75t…` | Uncertain significance | Injected (Li-Fraumeni demo) | Pathogenic | Live ClinVar | **Y** (VUS → P) | **Synthetic / hand-constructed** | Yes |
| T08 | TP53 c.524G>A — stable Pathogenic | TP53 | `17:g.7674220G>A` | `ga4gh:VA.0M5B6NauC6oH75t…` | Pathogenic | Test fixture | Pathogenic | Live ClinVar | **N** | **True negative (no change)** | No |
| T09 | TP53 c.733G>A (Gly245Ser) — VUS→Pathogenic | TP53 | `17:g.7673837G>A` | `ga4gh:VA.kPXkNfZjydIIDce…` | Uncertain significance | Injected | Pathogenic | Live ClinVar | **Y** (VUS → P) | **Synthetic / hand-constructed** | Yes |
| T10 | TP53 c.818G>A (Arg273His) — VUS→Likely pathogenic | TP53 | `17:g.7673802G>A` | `ga4gh:VA.IDf_Hnf7JcccElu…` | Uncertain significance | Injected | Likely pathogenic | Live ClinVar | **Y** (VUS → LP) | **Synthetic / hand-constructed** | Yes |
| T11 | TP53 c.659A>G — stable VUS | TP53 | `17:g.7676585C>T` | `ga4gh:VA.U4Zn0eUZIUtDhel…` | Uncertain significance | Test fixture | Uncertain significance | Live ClinVar | **N** | **True negative (no change)** | No |
| T12 | PMS2 c.137G>T (Arg46Leu) — VUS→Pathogenic | PMS2 | `7:g.6013029G>T` | `ga4gh:VA.ENqkJhVeImnXlGj…` | Uncertain significance | Injected (Lynch panel demo) | Pathogenic | Live ClinVar | **Y** (VUS → P) | **Synthetic / hand-constructed** | Yes |
| T13 | PMS2 c.137G>T — stable Pathogenic | PMS2 | `7:g.6013029G>T` | `ga4gh:VA.ENqkJhVeImnXlGj…` | Pathogenic | Test fixture | Pathogenic | Live ClinVar | **N** | **True negative (no change)** | No |
| T14 | MLH1 c.1732G>T (Glu578Ter) — VUS→Pathogenic | MLH1 | `3:g.37053549G>T` | `ga4gh:VA.0xhXu7fMh2mhwln…` | Uncertain significance | Injected | Pathogenic | **Documented fallback** (live often empty) | **Y** (VUS → P) | **Synthetic; live monitoring not proven** | Yes |
| T15 | Non-actionable gene — VUS→Pathogenic (threshold) | GENE1† | `17:g.43091984A>T` | `ga4gh:VA._yA0VPcdCofOjtw…` | Uncertain significance | Injected | Pathogenic (same locus as T01) | Live ClinVar on BRCA1 locus; gene overridden to GENE1 | **Y** (VUS → P) | **Actionability threshold test** (not an unchanged-variant negative) | No |

† T15 reuses BRCA1 coordinates but overrides `gene_symbol` to a non-actionable placeholder to test the actionability filter.

---

## How the validation harness works (mechanism)

1. **Baseline:** For every trial, the monitor compares against an **injected historical ClinVar classification** stored in a synthetic evidence snapshot — not a row loaded from a dated ClinVar release file (except where the injection *documents* a real past state, as in T01).
2. **Current:** In live mode, current evidence is fetched via VEP/gnomAD/ClinVar E-utilities. Offline mode uses `expected_current_clinsig` / `expected_live_current_clinsig` or repeats baseline.
3. **Pass rule:** `alerted == expected_alert` for all 15 rows; aggregate replay also requires zero false negatives and zero false positives on this set.
4. **`--seed-registry`:** After validation, variants are loaded into the registry and a live monitor run creates review-queue alerts. This is a **demo seed**, not a patient pipeline.

---

## Does the validation test specificity?

**Partially yes.**

- **Unchanged-variant specificity:** Six trials (T02, T04, T06, T08, T11, T13) hold baseline and current at the **same ClinVar tier** and expect **no alert**. These confirm the monitor stays silent when classification does not change.
- **Actionability specificity:** T15 confirms a VUS→Pathogenic tier change on a **non-actionable gene label** does not alert.
- **Not tested:** Specificity at scale; specificity across variant types (especially indels) in live monitor; false positives from conflicting ClinVar assertions; variants that fail normalization (they are absent from this set).

---

## Honest verdict (one paragraph)

**Current validation proves** that the monitor pipeline executes end-to-end: injected baselines are diffed against live (or documented-fallback) current evidence, actionability rules fire on VUS→pathogenic/LP transitions in configured actionable genes, and unchanged or non-actionable cases can be held silent on this small curated set. **It does NOT yet prove** sensitivity or specificity on **real historical ClinVar reclassifications** drawn from release archives, performance at scale (N≫15), trustworthy behavior on indels and core genes with known VRS failures (PALB2, ATM, CHEK2, PTEN), or that live monitoring works for MLH1 and other loci where ClinVar fetch returns no assertion. The 15 trials are overwhelmingly **scenario replays** (inject old tier, compare to today’s ClinVar), not a retrospective study; T01 is the only case with explicit documentation tying baseline to a real historical arc (VCV004851990, 2015 baseline date). **Priority 2** (ClinVar archive replay at hundreds of variants) is required before claiming clinical credibility.

---

## Implications for next priorities (guide alignment)

| Priority | Implication from this audit |
|----------|----------------------------|
| **P0** | Complete — this document. |
| **P1** | Required before pilot: silent normalization failures are not represented in this validation set; indels (T05) and MLH1 (T14) rely on fallbacks or live gaps. |
| **P2** | Must replace injected baselines with dated ClinVar release snapshots for real sensitivity/specificity claims. |
| **P3** | Do not claim “validated on historical reclassifications” in partner materials until P2 is done. |
| **P4** | Unchanged — defer production infra until partner. |

---

*This audit is engineering characterization, not clinical or regulatory validation.*
