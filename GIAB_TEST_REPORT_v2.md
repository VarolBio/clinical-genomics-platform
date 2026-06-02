# GIAB HG002 benchmark report (corrective v2)

**Sample:** HG002 (GIAB Ashkenazim trio son) — benchmark genome, **not a patient**.

Corrective re-run: real `bcftools norm` path, multi-allelic alleles counted, ClinVar positive/negative controls. **Not** clinical validation or reclassification detection.

## Normalization engine (primary)

- **bcftools:** `bcftools 1.23.1`
- **Path used:** bcftools norm -m- (required; no Python fallback in benchmark)

## Data provenance

- **Release:** NIST GIAB HG002 GRCh38 small-variant benchmark v4.2.1
- **Build:** GRCh38 (matches platform default)
- **VCF:** https://ftp-trace.ncbi.nlm.nih.gov/ReferenceSamples/giab/release/AshkenazimTrio/HG002_NA24385_son/NISTv4.2.1/GRCh38/HG002_GRCh38_1_22_v4.2.1_benchmark.vcf.gz
- **BED:** https://ftp-trace.ncbi.nlm.nih.gov/ReferenceSamples/giab/release/AshkenazimTrio/HG002_NA24385_son/NISTv4.2.1/GRCh38/HG002_GRCh38_1_22_v4.2.1_benchmark_noinconsistent.bed
- **Local data dir:** `/Users/bora/clinical-genomics-platform/.giab-data`

## Step 0 — Codebase map

- **VCF ingest:** `clinical_genomics.ingestion.pipeline.ingest_vcf` / CLI `cgplatform ingest-vcf`
- **Canonical norm + VRS:** `clinical_genomics.ingestion.canonical.resolve_canonical` (bcftools norm → VRS; failures → `normalization_failed`)
- **Monitor:** `clinical_genomics.monitor.runner.run_monitor`
- **Actionable genes:** `DEFAULT_ACTIONABLE_GENES` in `monitor/thresholds.py`
- **UNMONITORED:** variants with `monitoring_status != monitored` surfaced in monitor `errors`
- **Expected build:** GRCh38 (`GenomeBuild.GRCH38`)

## ClinVar match controls

- **Positive controls matched:** 3/3
- **Negative controls (no false match):** 2/2

### Positive controls

- `10:87863959 G>A` norm=bcftools rep=G>A ClinVar matched=True VCV000810888
- `13:32315226 G>A` norm=bcftools rep=G>A ClinVar matched=True VCV000209598
- `10:87864103 CT>C` norm=bcftools rep=CT>C ClinVar matched=True VCV000492723

### Negative controls

- `17:10000000 A>T` matched=False pass=True
- `22:20000000 G>A` matched=False pass=True

## Test A — Actionable panel ∩ GIAB high-confidence

- Variants ingested (panel ∩ GIAB BED, includes split multi-allelic): **1,053**
- Monitored (VRS OK, bcftools norm): **1,053**
- UNMONITORED: **0**
- bcftools norm count: **1,053**
- Multi-allelic sites / expanded alleles: **47781** / **95562**
- Symbolic alleles (flagged, not dropped): **0**
- Round-trip (`monitored + unmonitored == ingested`): **PASS**

### SNV vs indel normalization

| Type | Total | Monitored | UNMONITORED | Success rate |
|------|-------|-----------|-------------|--------------|
| snv | 872 | 872 | 0 | 100.0% |
| insertion | 83 | 83 | 0 | 100.0% |
| deletion | 98 | 98 | 0 | 100.0% |

### Per-gene counts (panel)

- MSH2: 299
- ATM: 159
- CHEK2: 101
- BRCA2: 97
- MLH1: 82
- MSH6: 79
- PALB2: 78
- PMS2: 77
- PTEN: 40
- TP53: 21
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
- `11:108229287 A>G` — ClinVar matched: True, sig=Conflicting classifications of pathogenicity
- `11:108230007 A>T` — ClinVar matched: False
- `11:108230765 A>G` — ClinVar matched: False
**CHEK2**
- `22:29083896 G>T` — ClinVar matched: False
- `22:29083902 C>A` — ClinVar matched: False
- `22:29084036 G>T` — ClinVar matched: False
- `22:29084329 T>TG` — ClinVar matched: False
- `22:29084412 T>A` — ClinVar matched: False
**PTEN**
- `10:87863959 G>A` — ClinVar matched: True, sig=Benign/Likely benign
- `10:87864103 CT>C` — ClinVar matched: True, sig=Likely benign
- `10:87864144 G>C` — ClinVar matched: True, sig=Pathogenic
- `10:87864665 G>A` — ClinVar matched: False
- `10:87866329 T>A` — ClinVar matched: False

### UNMONITORED (hand-classified)

- None in Test A.

## Test B — Scale normalization (GIAB high-confidence only)

- Mode: single pass max=150000
- VCF data rows scanned: **148,438**
- Multi-allelic sites: **1,562**
- bcftools-normalized: **150,000**
- Ingested (in GIAB BED): **150,000**
- Monitored: **150,000** (100.00%)
- UNMONITORED: **0** (0.00%)
- Round-trip: **PASS**
- Elapsed: 3.9s

### Failure root causes (top)


## Test C — Restraint guard

- Variants annotated + monitored: **80**
- Alerts created (immediate re-check): **0**
- Changes detected: **0**
- Log-only events: **0**

No clinician alerts on immediate re-monitor (expected for stable baseline).

## Verdict

Test A processed 1053 panel variants in GIAB high-confidence regions; 1053 normalized to VRS and 0 were explicitly UNMONITORED (round-trip passed). Test B stress-run normalized 150,000 GIAB benchmark variants with 100.00% success at 4s (laptop cap — full benchmark has ~3.85M variants in GIAB BED; re-run without --max-variants for exhaustive Test B). This does **not** prove reclassification detection (archive study) or clinical validity; HG002 is a healthy benchmark genome, not a proband case.
