# Results one-pager — reclassification monitoring (v0.5.0 demo)

**For:** Laboratory / genetics clinic leadership  
**Question answered:** *If ClinVar classification changes after sign-out, would this system surface it for human review — without crying wolf?*

---

## What we built

A **last-mile** workflow that sits **after** the lab signs out a report:

1. **Monitor** stored variants against current ClinVar (and related evidence).
2. **Alert** counselors when a clinically meaningful tier change occurs in an **actionable gene** (hereditary cancer panel first).
3. **Draft** clinician- and patient-facing language from evidence (human-edited).
4. **Require explicit human steps** before anything is “sent” — approve alert ≠ approve draft ≠ send.

Nothing is auto-sent to patients in the current demo.

---

## Evidence summary (May 2026)

### Archive replay study — 112 cases, offline

| Metric | Result |
|--------|--------|
| **Sensitivity** (real changes that should alert) | **100%** (32/32) |
| **Specificity** (unchanged variants that should stay silent) | **100%** (80/80) |
| **Variants that could not be monitored** | **0** (of 112) |

**Genes covered in study:** BRCA1, BRCA2, TP53, PMS2, PALB2, ATM, PTEN, CHEK2, MLH1  

**Variant types:** SNVs and indels on real GRCh38 coordinates.

Full report: [`retrospective_validation/report.md`](../retrospective_validation/report.md)

### Smaller curated set — 15 trials (live ClinVar where possible)

- **8** scenarios expected to alert (mostly VUS → pathogenic/LP in actionable genes).
- **7** scenarios expected to stay silent (stable classifications + one non-actionable gene control).
- All **15/15** pass when run with `cgplatform monitor validate`.

Honest characterization: [`validation_audit.md`](../validation_audit.md)

---

## What this proves vs what it does not

| Proves | Does not yet prove |
|--------|---------------------|
| Monitor logic fires on VUS→pathogenic/LP in configured actionable genes | Calendar **lead time** (“how many months earlier than manual review?”) |
| System stays silent on unchanged tiers in the test set | Performance on **your lab’s full historical cohort** without a joint replay |
| End-to-end human-gated UI workflow (alert → draft → send logged) | **FDA/CLIA-validated** clinical performance |
| Normalization works on core hereditary-cancer loci tested (incl. PALB2, ATM, CHEK2, PTEN, indels) | Production HIPAA hosting, EHR delivery, or validated letter content |

**Plain language:** The engine behaves correctly on a large structured test set and a smaller live-ClinVar set. A pilot with **your** historical reclassifications is the next step to credibility.

---

## Human-in-the-loop (non-negotiable)

```
Evidence change detected → counselor reviews alert → edits draft → approves → separately confirms send
```

- Software **does not** decide that a patient must be recontacted.
- Software **does not** issue a new primary classification for clinical reliance without review.
- Every step is **audit-logged**.

---

## Recommended next step

A **shadow pilot** (see [02-pilot-proposal.md](02-pilot-proposal.md)): replay 12–24 months of your signed-out variants against ClinVar history; counselors rate alerts without contacting patients.

---

*Reproducible locally: `cgplatform monitor archive-study` (offline) and `cgplatform monitor validate --seed-registry` (live demo queue).*
