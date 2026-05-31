# Clinical Genomics Platform

Last-mile clinical genomics platform with a **non-removable human-in-the-loop gate**.

Implements **Phases 0–6**: ingest → evidence → monitor → RAG drafts → **clinician review UI → explicit send → outcomes**.

## Quick start

```bash
pip install -e ".[dev,api]"
cgplatform init-db
cgplatform serve   # Review UI at http://127.0.0.1:8080/
```

## End-to-end workflow

```bash
# 1. Ingest + annotate (baseline evidence)
cgplatform ingest-vcf tests/fixtures/sample_grch38.vcf --case-id demo-001 --subject-id p-001 --save
cgplatform annotate --vcf tests/fixtures/sample_grch38.vcf --case-id demo-001 --subject-id p-001 --save

# 2. Monitor for changes
cgplatform monitor run

# 3. Draft patient/clinician communications
cgplatform communicate draft --alert-id <id> --save

# 4. Review in browser
cgplatform serve

# Or CLI:
cgplatform workflow queue
cgplatform workflow show <alert-id> --actor "GC Jane Doe"
cgplatform workflow send <draft-id> --actor "GC Jane Doe" --confirm

# 5. Record outcome
cgplatform workflow outcome <alert-id> --case-id demo-001 --actor "GC Jane Doe" --recontacted
```

## Phase 6: Human-in-the-loop gate

```
Alert → review → draft → edit → approve → explicit send (confirm) → outcome logged
         ↑__________________|              |
              audit log at every step
```

| Step | Gate |
|------|------|
| Alert | Clinician approves/rejects |
| Draft | GC edits + approves |
| Send | Requires `--confirm`; draft must be `approved` |
| Patient delivery | Logged only in dev — integrate portal/EHR in production |

**Nothing auto-sends.** Approve ≠ send.

## API endpoints

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/queue` | Review queue |
| GET | `/api/cases/{alert_id}` | Full case + audit (logs view) |
| POST | `/api/alerts/{id}/approve` | Approve alert |
| POST | `/api/drafts/{id}/approve` | Edit + approve draft |
| POST | `/api/drafts/{id}/send` | Explicit send (`confirm: true`) |
| POST | `/api/outcomes` | Structured outcome |
| GET | `/api/audit/{alert_id}` | Audit trail |

## Regulatory posture

- CDS carve-out: software surfaces evidence and drafts; humans decide
- Immutable audit: `workflow_audit_log` + legacy `alert_audit_log`
- Language: "evidence update detected" — not "reclassified"

## Next: Phase 7

Retrospective validation study (GIAB, ClinGen panels, historical ClinVar replay).

## License

Proprietary — not for clinical use without validation and regulatory review.
