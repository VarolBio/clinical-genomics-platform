# GIAB HG002 benchmark report

**Sample:** HG002 (GIAB Ashkenazim trio son) — benchmark genome, **not a patient**.

This report documents **ingest + normalization robustness** at scale. It does **not** validate reclassification detection (see archive study) or clinical diagnostic performance.

## Data provenance

- **Release:** NIST GIAB HG002 GRCh38 small-variant benchmark v4.2.1
- **Build:** GRCh38 (matches platform default)
- **VCF:** [https://ftp-trace.ncbi.nlm.nih.gov/ReferenceSamples/giab/release/AshkenazimTrio/HG002_NA24385_son/NISTv4.2.1/GRCh38/HG002_GRCh38_1_22_v4.2.1_benchmark.vcf.gz](https://ftp-trace.ncbi.nlm.nih.gov/ReferenceSamples/giab/release/AshkenazimTrio/HG002_NA24385_son/NISTv4.2.1/GRCh38/HG002_GRCh38_1_22_v4.2.1_benchmark.vcf.gz)
- **BED:** [https://ftp-trace.ncbi.nlm.nih.gov/ReferenceSamples/giab/release/AshkenazimTrio/HG002_NA24385_son/NISTv4.2.1/GRCh38/HG002_GRCh38_1_22_v4.2.1_benchmark_noinconsistent.bed](https://ftp-trace.ncbi.nlm.nih.gov/ReferenceSamples/giab/release/AshkenazimTrio/HG002_NA24385_son/NISTv4.2.1/GRCh38/HG002_GRCh38_1_22_v4.2.1_benchmark_noinconsistent.bed)
- **Local data dir:** `/Users/bora/clinical-genomics-platform/.giab-data`

## Step 0 — Codebase map

- **VCF ingest:** `clinical_genomics.ingestion.pipeline.ingest_vcf` / CLI `cgplatform ingest-vcf`
- **Canonical norm + VRS:** `clinical_genomics.ingestion.canonical.resolve_canonical` (bcftools norm → VRS; failures → `normalization_failed`)
- **Monitor:** `clinical_genomics.monitor.runner.run_monitor`
- **Actionable genes:** `DEFAULT_ACTIONABLE_GENES` in `monitor/thresholds.py`
- **UNMONITORED:** variants with `monitoring_status != monitored` surfaced in monitor `errors`
- **Expected build:** GRCh38 (`GenomeBuild.GRCH38`)

## Test A — Actionable panel ∩ GIAB high-confidence

- Variants ingested (panel ∩ GIAB BED): **1,043**
- Monitored (VRS OK): **1,043**
- UNMONITORED / normalization_failed: **0**
- Round-trip check: **PASS**

### SNV vs indel normalization


| Type      | Total | Monitored | UNMONITORED | Success rate |
| --------- | ----- | --------- | ----------- | ------------ |
| snv       | 872   | 872       | 0           | 100.0%       |
| insertion | 78    | 78        | 0           | 100.0%       |
| deletion  | 93    | 93        | 0           | 100.0%       |


### Per-gene counts (panel)

- MSH2: 295
- ATM: 159
- CHEK2: 101
- BRCA2: 97
- MLH1: 80
- MSH6: 79
- PMS2: 77
- PALB2: 76
- PTEN: 40
- TP53: 19
- EPCAM: 12
- BRCA1: 8

### Priority gene ClinVar spot-check

**PALB2**

- `16:23604444 C>T` — ClinVar matched: False
- `16:23605073 C>CA` — ClinVar matched: False
- `16:23605142 C>A` — ClinVar matched: False
- `16:23605893 T>C` — ClinVar matched: False
- `16:23606618 C>T` — ClinVar matched: False
**ATM**
- `11:108223106 G>A` — ClinVar matched: True, sig=Uncertain significance
- `11:108224493 A>G` — ClinVar matched: False
- `11:108229287 A>G` — ClinVar matched: False
- `11:108230007 A>T` — ClinVar matched: False
- `11:108230765 A>G` — ClinVar matched: False
**CHEK2**
- `22:29083896 G>T` — ClinVar matched: False
- `22:29083902 C>A` — ClinVar matched: False
- `22:29084036 G>T` — ClinVar matched: False
- `22:29084329 T>TG` — ClinVar matched: False
- `22:29084412 T>A` — ClinVar matched: False
**PTEN**
- `10:87863959 G>A` — ClinVar matched: False
- `10:87864104 T>-` — ClinVar matched: False
- `10:87864144 G>C` — ClinVar matched: True, sig=Pathogenic
- `10:87864665 G>A` — ClinVar matched: False
- `10:87866329 T>A` — ClinVar matched: False

### Notes

- Multi-allelic VCF rows are skipped by the parser (not counted as ingested).
- Full GIAB high-confidence BED contains **3,854,607** small variants (~4.0M); Test B used `--max-variants` when noted in mode.
- `bcftools` was not on PATH; normalization used Python fallback (same as many laptops).

### UNMONITORED sample (manual classification)

- None in Test A — all 1,043 panel variants received VRS IDs.

## Test B — Scale normalization (GIAB high-confidence only)

- Mode: single pass max=150000
- VCF rows scanned: **155,592**
- Ingested (in GIAB BED): **150,000**
- Monitored: **150,000** (100.00%)
- UNMONITORED: **0** (0.00%)
- Round-trip: **PASS**
- Elapsed: 46.2s

### Failure root causes (top)

## Test C — Restraint guard

- Variants annotated + monitored: **80**
- Alerts created (immediate re-check): **0**
- Changes detected: **1**
- Log-only events: **1**

No clinician alerts on immediate re-monitor (expected for stable baseline).

## Verdict

Test A processed 1043 panel variants in GIAB high-confidence regions; 1043 normalized to VRS and 0 were explicitly UNMONITORED (round-trip passed). Test B stress-run normalized 150,000 GIAB benchmark variants with 100.00% success at 46s (laptop cap — full benchmark has 3,854,607 variants in GIAB BED; re-run without `--max-variants` for exhaustive Test B). This does **not** prove reclassification detection (archive study) or clinical validity; HG002 is a healthy benchmark genome, not a proband case.