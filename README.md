# Clinical Genomics Platform

Last-mile clinical genomics platform with a **non-removable human-in-the-loop gate**.

Implements **Phases 0–6**: ingest → evidence → monitor → RAG drafts → **clinician review UI → explicit send → outcomes**.

**Demo only — not for clinical use** without validation and regulatory review.

---

## Getting started

### What you need

- **macOS or Linux** (tested on macOS)
- **Python 3.11+**
- **Internet** for live ClinVar/VEP steps (not required for the archive study below)

### 1. Open the project and create a virtual environment

```bash
cd /Users/bora/clinical-genomics-platform

python3.11 -m venv .venv
source .venv/bin/activate
```

If `python3.11` is missing, install it first (e.g. `brew install python@3.11` on macOS).

### 2. Install the platform

```bash
pip install -e ".[dev,api]"
```

Confirm the CLI works:

```bash
cgplatform --help
```

### 3. Configure the database (local demo)

The repo includes a `.env` file that points at a **SQLite** database in the project folder:

```
DATABASE_URL=sqlite+pysqlite:///./clinical_genomics.db
```

No Docker or PostgreSQL is required for local use. Create the database tables:

```bash
cgplatform init-db
```

---

## Path A — Archive study only (offline, ~1 minute)

No browser, no network. Validates the monitor engine on 100+ curated cases and writes a report.

```bash
source .venv/bin/activate
cd /Users/bora/clinical-genomics-platform

cgplatform monitor archive-study
```

**Output:**

- `retrospective_validation/report.md` — sensitivity, specificity, confusion matrix, misses
- `retrospective_validation/results.json` — machine-readable metrics

Optional:

```bash
cgplatform monitor archive-study --fail-on-miss   # exit with error if any case fails
```

Regenerate the truth set after editing cases:

```bash
python scripts/generate_archive_truth_set.py
cgplatform monitor archive-study
```

---

## Path B — Review UI (browser workflow)

Use this when you want to click through alerts, drafts, and the 3-step approve workflow.

### 1. Load demo cases into the review queue

Needs network (live ClinVar). Takes about 1–2 minutes.

```bash
source .venv/bin/activate
cd /Users/bora/clinical-genomics-platform

cgplatform monitor validate --seed-registry
```

You should see at the end:

```text
Review queue: N case(s) in the database.
```

### 2. Start the web UI

```bash
cgplatform serve
```

Open in your browser: **http://127.0.0.1:8080/**

### 3. Use the UI

1. Enter your name under **Your ID** (e.g. `GC Jane Doe`).
2. Select a case from the **Review Queue** on the left.
3. **Step 1** — Approve or reject the alert.
4. **Step 2** — Click **Generate communication draft** if there is no draft yet, then review and approve the draft.
5. **Step 3** — **Send to patient (confirm)** is a separate, logged action (no real email in demo).

**Clear all cases** (sidebar) removes the queue; run `--seed-registry` again to refill.

### Useful CLI checks

```bash
cgplatform workflow queue          # list cases in the terminal
cgplatform workflow clear --yes    # wipe queue (then re-seed)
```

---

## Partner / pilot materials

For labs or clinics evaluating a shadow pilot, see **[`partner_readiness/`](partner_readiness/)** (results one-pager, pilot proposal, privacy posture, non-device positioning).

---

## Quick reference

| Goal | Command |
|------|---------|
| First-time DB setup | `cgplatform init-db` |
| Offline validation report | `cgplatform monitor archive-study` |
| Fill review queue (demo) | `cgplatform monitor validate --seed-registry` |
| Open review UI | `cgplatform serve` → http://127.0.0.1:8080/ |
| List queue | `cgplatform workflow queue` |
| Clear queue | `cgplatform workflow clear --yes` |

---

## GIAB HG002 benchmark (ingest + normalization)

Stress-test **ingest → VRS normalization** on the NIST GIAB HG002 truth VCF (GRCh38 v4.2.1). **Not clinical validation** — HG002 is a benchmark genome, not a patient.

```bash
python scripts/run_giab_benchmark.py --download-only
python scripts/run_giab_benchmark.py --test-a --test-b --max-variants 150000 --test-c
```

Report: [`GIAB_TEST_REPORT.md`](GIAB_TEST_REPORT.md). Data downloads to `.giab-data/` (gitignored). See [`benchmarks/giab/DOWNLOAD.md`](benchmarks/giab/DOWNLOAD.md).

---

## Reclassification validation

| Command | What it does |
|---------|----------------|
| `cgplatform monitor validate` | 15 curated trials vs **live** ClinVar (needs network) |
| `cgplatform monitor validate --offline` | Same trials, no network (synthetic current sigs) |
| `cgplatform monitor archive-study` | **112-case** offline archive replay → `retrospective_validation/report.md` |

See [`validation_audit.md`](validation_audit.md) (what the 15 trials prove) and [`STATUS.md`](STATUS.md) (pilot readiness).

Curated cases: `data/clinvar_reclassifications.json`. Archive truth set: `retrospective_validation/archive_truth_set.json`.

---

## End-to-end workflow (advanced)

```bash
# 1. Ingest + annotate (baseline evidence)
cgplatform ingest-vcf tests/fixtures/sample_grch38.vcf --case-id demo-001 --subject-id p-001 --save
cgplatform annotate --vcf tests/fixtures/sample_grch38.vcf --case-id demo-001 --subject-id p-001 --save

# 2. Monitor for changes
cgplatform monitor run

# 3. Draft communications (or use "Generate draft" in the UI)
cgplatform communicate draft --alert-id <id> --save

# 4. Review in browser
cgplatform serve
```

---

## Human-in-the-loop gate

```
Alert → review → draft → edit → approve → explicit send (confirm) → outcome logged
```

| Step | Meaning |
|------|---------|
| Approve alert | Does **not** contact the patient |
| Approve draft | Still **not** sent |
| Send (confirm) | Logged only in demo |

**Nothing auto-sends.** Approve ≠ send.

---

## API (when `cgplatform serve` is running)

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/queue` | Review queue |
| GET | `/api/cases/{alert_id}` | Case detail + audit |
| POST | `/api/alerts/{id}/approve` | Approve alert |
| POST | `/api/alerts/{id}/generate-draft` | Create draft from UI |
| POST | `/api/drafts/{id}/approve` | Approve draft |
| POST | `/api/drafts/{id}/send` | Send (`confirm: true`) |
| POST | `/api/queue/clear` | Clear demo queue |

---

## Troubleshooting

| Problem | Fix |
|---------|-----|
| `command not found: cgplatform` | Run `source .venv/bin/activate` |
| Empty review queue | Run `cgplatform monitor validate --seed-registry` (not `validate` alone) |
| Buttons do nothing / API errors | Restart `cgplatform serve` after code changes |
| `DATABASE_URL required` | Run commands from project root (`.env` is loaded automatically) |
| Old cases after clear | Run `--seed-registry` again |

---

## License

Proprietary — not for clinical use without validation and regulatory review.
