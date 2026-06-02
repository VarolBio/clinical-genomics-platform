# Non-device positioning — clinical decision support

**Purpose:** Articulate how the Clinical Genomics Platform is intended to be used so it remains **human-in-the-loop clinical decision support (CDS)**, not software that independently drives diagnosis or patient management.

*This is product-intent documentation for partners and advisors — not legal labeling. Regulatory classification must be confirmed with qualified regulatory counsel.*

---

## Intended user

- **Board-certified genetic counselors**, geneticists, and laboratory directors trained in variant interpretation.
- Users who are expected to **independently judge** whether an evidence change warrants patient follow-up.

---

## Intended use

The software:

1. **Monitors** previously reported variants for **changes in external evidence** (primarily ClinVar classification and related context).
2. **Notifies** the clinician that a change may warrant review.
3. **Drafts** language to support clinician and patient communication, based on supplied evidence.
4. **Records** human decisions (approve, reject, send) in an audit trail.

The software **does not**:

- Replace sign-out interpretation or primary variant classification.
- Automatically change a patient’s record, billing, or care plan.
- Automatically contact patients without a separate, logged human confirmation.
- Claim to **resolve** variants of uncertain significance.

---

## Why this is “decision support,” not primary interpretation

| Characteristic | Our platform |
|----------------|--------------|
| **Source of truth** | External databases (ClinVar, etc.) — not a new classifier |
| **Output** | “Evidence update detected” + drafts for review |
| **Decision** | Human approves alert, edits draft, explicitly sends |
| **Failure mode** | If unsure, counselor rejects or defers — no default “pathogenic” |
| **Autonomy** | No closed loop from alert to patient without human steps |

FDA CDS guidance (general industry reading): tools that **display and organize** evidence for professional review, where the professional does not rely primarily on the software to make the clinical decision, may qualify for CDS enforcement discretion — **if** transparency and human judgment requirements are met. **Counsel must confirm.**

---

## Language we use vs avoid

| Use | Avoid |
|-----|-------|
| “Evidence update detected” | “Patient reclassified” |
| “Draft for your review” | “Recommended diagnosis” |
| “May warrant counselor attention” | “You must recontact patient” |
| “ClinVar moved toward pathogenic” | “Variant is pathogenic” (as system verdict) |
| “Approve alert” / “Approve draft” | “Auto-approve” |

UI and alerts are written to keep accountability on the **clinician**.

---

## Human-in-the-loop gates (technical enforcement)

```
Step 1: Approve alert     — confirms review of evidence change (no patient contact)
Step 2: Approve draft     — confirms edited communication (still not sent)
Step 3: Send (confirm)    — separate explicit action; logged only in demo
```

**Approve ≠ send.** These are distinct API calls and UI steps; removing them would be a product policy violation, not a configuration toggle.

---

## AI / LLM role

- Drafts are **starting points** from evidence context (template or LLM in development).
- **Guardrails** flag unsupported claims; counselor must edit.
- LLM does **not** assign ACMG class for clinical sign-out.
- Counselor rating and medico-legal sign-off remain with the clinic.

---

## What would change regulatory posture (out of scope for v0.5)

The following would likely require formal device / SaMD analysis if pursued without redesign:

- Autonomous patient outreach without counselor review.
- Presenting a **single actionable classification** as the primary output for clinical reliance without independent expert review.
- Closed-loop integration that updates EHR problem lists or orders tests without human confirmation.
- Claims of **sensitivity/specificity for patient outcomes** in marketing without validation.

---

## Clinical accountability

| Accountability | Holder |
|----------------|--------|
| Patient care decisions | Licensed clinician / lab director |
| Sign-out classification | Issuing laboratory |
| Whether to recontact | Counselor + clinic policy |
| Accuracy of external evidence | ClinVar/submitters; we surface changes |
| Draft letter content | Editing counselor |

---

## Summary for partners

> This platform is a **workflow and alerting tool** for professionals who already own variant interpretation and patient communication. It helps teams **notice** when external evidence changes and **draft** communications faster — it does not replace professional judgment or primary diagnostic work.

---

*Seek qualified regulatory and legal advice before commercial distribution or use with identifiable patients in your jurisdiction.*
