# Pilot proposal — hereditary cancer reclassification monitoring

**Proposed duration:** 8–12 weeks  
**Phase 1 posture:** **Shadow mode** — no automated patient contact  
**Disease area:** Hereditary cancer (BRCA1/2, TP53, Lynch genes, CHEK2, ATM, PALB2, PTEN, etc.)

---

## Problem

Patients receive a genetic result at sign-out based on **today’s** evidence. When ClinVar or consensus classification **changes later** (e.g. VUS → pathogenic), laboratories and clinics often lack a systematic way to:

- Know **which** prior patients are affected,
- **Prioritize** counselor workload,
- **Draft** consistent recontact communications,
- Prove **who approved** what was sent and when.

---

## What the platform delivers (pilot scope)

| Deliverable | Description |
|-------------|-------------|
| **Continuous monitoring** | Periodic check of your signed-out variant list vs current ClinVar |
| **Prioritized alerts** | Actionable-gene tier changes surfaced for human review (not all VUS noise) |
| **Draft communications** | Clinician + patient letter **drafts** from evidence context (edited before use) |
| **Audit trail** | Immutable log: viewed, approved, rejected, sent, outcomes |
| **Shadow metrics** | “How many historical reclassifications would we have caught?” |

**Out of scope for phase 1:** Production EHR integration, automated email/portal delivery, billing, full-panel exome-wide surveillance without agreement.

---

## Data needed from partner

Minimum viable (choose what your governance allows):

| Option | Data | Identifiers |
|--------|------|-------------|
| **A — Preferred for shadow** | De-identified variant list per sign-out: chrom, pos, ref, alt, build, gene, sign-out date, classification at sign-out | No PHI; internal study ID only |
| **B** | Historical VCF + gene panel manifest | De-identified per IRB/policy |
| **C — Richest** | Above + counselor annotation of which cases were recontacted in reality | Enables sensitivity/specificity vs ground truth |

**Consent:** Use only variants and cases where recontact and secondary findings policies already permit internal quality review. We do not require new patient contact for phase 1.

---

## Pilot phases

### Phase 1a — Shadow replay (weeks 1–4)

- Ingest historical signed-out variants with **baseline classification at sign-out**.
- Run monitor against **current** ClinVar (or dated archive if you have it).
- Deliver: list of “would-have-alerted” cases with evidence diff summary.
- **Counselors rate** each: *would have changed management?* / *false alarm?*

**Success metric:** ≥80% counselor agreement that true positives are “worth a look”; ≤10% flagged as clear false positives on sample review (target to calibrate with you).

### Phase 1b — Live shadow (weeks 5–8)

- Weekly monitor on **new** sign-outs (still no auto-send).
- Counselors use review UI in **read-only or draft-only** mode.
- Time-on-task measured: minutes per alert vs manual ClinVar checking.

**Success metric:** Median review time per actionable alert <15 minutes including draft edit (hypothesis to validate).

### Phase 1c — Optional send rehearsal (weeks 9–12)

- For volunteers: walk through approve → explicit send on **test cases** or synthetic IDs.
- Delivery remains **manual** (your portal) or logged-only until legal/comms sign-off.

---

## Roles

| Role | Commitment |
|------|------------|
| **Lab / bioinformatics** | One-time variant export + build confirmation (GRCh38) |
| **Lead counselor / GC** | 2–4 h/month rating alerts and drafts |
| **Medical director** | One-time sign-off on intended use language and actionability gene list |
| **Platform team** | Ingest, monitor runs, weekly summary, bug fixes |

---

## Success metrics (agreed up front)

1. **Detection:** Count of historical tier changes in actionable genes that the monitor flags.
2. **Precision (counselor-rated):** % of flagged alerts rated “clinically meaningful.”
3. **Workflow:** % of alerts with completed human review within agreed SLA (e.g. 5 business days).
4. **Safety:** Zero unapproved auto-sends (by design — verified in audit log).
5. **Efficiency (optional):** Counselor-estimated time saved vs manual variant checking.

---

## What we will not do in phase 1

- Store identifiable patient data without a signed data agreement and security review.
- Present AI output as a **diagnosis** or **final classification**.
- Remove human approval gates.
- Promise regulatory clearance or clinical validity.

---

## After the pilot

If metrics meet agreed thresholds, phase 2 would be scoped **with** you: auth, hosting, delivery channel, gene list, and formal validation plan — not assumed in advance.

---

## Contact / next step

1. Review [03-data-handling-privacy.md](03-data-handling-privacy.md) and [04-non-device-positioning.md](04-non-device-positioning.md).
2. Confirm disease area (hereditary cancer) and data option (A/B/C).
3. Schedule 60-minute kickoff: gene list, export format, counselor shadow workflow.
