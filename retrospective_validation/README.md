# Retrospective validation (Priority 2)

Offline ClinVar **archive replay** study: compare monitor alerts when baseline = old-release classification and current = new-release classification.

## Run the study

```bash
cgplatform monitor archive-study
```

Outputs:

- `report.md` — human-readable summary, confusion matrix, stratification, miss catalog
- `results.json` — machine-readable results for CI or dashboards

Options:

```bash
cgplatform monitor archive-study --fail-on-miss   # exit 1 if any FN/FP
cgplatform monitor archive-study --output-dir ./out
```

## Regenerate the truth set

```bash
python scripts/generate_archive_truth_set.py
```

This merges:

1. Cases from `data/clinvar_reclassifications.json`
2. Panel expansions (PALB2, ATM, PTEN, CHEK2, indels)
3. A **synthetic grid** — tier transitions on real GRCh38 loci (scales specificity testing)

## Files

| File | Purpose |
|------|---------|
| `archive_truth_set.json` | Positives + negatives with old/new ClinVar sigs |
| `report.md` | Generated study report (git may include last run) |
| `results.json` | Generated metrics + per-case outcomes |

## Interpretation

See also [`validation_audit.md`](../validation_audit.md) (Priority 0) for what the smaller 15-trial harness proves vs does not prove.

This study measures the **monitor engine** on many loci; it is not a substitute for a full ClinVar VCF release diff at production scale.
