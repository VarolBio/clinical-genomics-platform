# ClinVar archive retrospective study

**Cases in truth set:** 112 (32 expected alerts, 80 expected silent)
**Evaluated:** 112 | **Unmonitored (skipped):** 0

## Summary

| Metric | Value |
|--------|-------|
| Sensitivity | 100.0% |
| Specificity | 100.0% |
| True positives | 32 |
| False negatives | 0 |
| False positives | 0 |
| True negatives | 80 |

## Confusion matrix

```
                    Alerted    Silent
Expected alert          32         0
Expected silent          0        80
```

## Lead time

Each case models detection at the first monitor pass after new_release appears; with only two snapshots we cannot measure calendar delay — only alert vs silence.

## Stratification by gene

| Gene | N | TP | FN | FP | TN |
|------|---|----|----|----|-----|
| ATM | 7 | 2 | 0 | 0 | 5 |
| BRCA1 | 21 | 6 | 0 | 0 | 15 |
| BRCA2 | 14 | 4 | 0 | 0 | 10 |
| CHEK2 | 7 | 2 | 0 | 0 | 5 |
| MLH1 | 7 | 2 | 0 | 0 | 5 |
| PALB2 | 14 | 4 | 0 | 0 | 10 |
| PMS2 | 7 | 2 | 0 | 0 | 5 |
| PTEN | 7 | 2 | 0 | 0 | 5 |
| TP53 | 28 | 8 | 0 | 0 | 20 |

## Stratification by variant type

| Type | N | TP | FN | FP | TN |
|------|---|----|----|----|-----|
| indel | 28 | 8 | 0 | 0 | 20 |
| snv | 84 | 24 | 0 | 0 | 60 |

## Stratification by provenance

| Provenance | N | TP | FN | FP | TN |
|------------|---|----|----|----|-----|
| documented_curated | 5 | 5 | 0 | 0 | 0 |
| documented_historical | 8 | 8 | 0 | 0 | 0 |
| synthetic_replay_on_real_locus | 90 | 19 | 0 | 0 | 71 |
| true_negative_unchanged | 9 | 0 | 0 | 0 | 9 |

## Misses (honest catalog)

No misses — all evaluated cases matched expectation.

## Honest limitations

- Many cases use **synthetic tier transitions on real GRCh38 loci** (provenance `synthetic_replay_on_real_locus`), not independent ClinVar release diffs.
- Documented historical positives are a small subset; see `validation_audit.md`.
- Lead time is modeled as immediate detection at the new-release snapshot.
- Refresh truth set: `python scripts/generate_archive_truth_set.py`

*Engineering study — not clinical validation.*
