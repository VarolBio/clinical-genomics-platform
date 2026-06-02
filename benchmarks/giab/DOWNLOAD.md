# GIAB HG002 data (outside git)

Platform build: **GRCh38**. Use matching GIAB release **NIST v4.2.1**.

| File | URL |
|------|-----|
| Benchmark VCF | https://ftp-trace.ncbi.nlm.nih.gov/ReferenceSamples/giab/release/AshkenazimTrio/HG002_NA24385_son/NISTv4.2.1/GRCh38/HG002_GRCh38_1_22_v4.2.1_benchmark.vcf.gz |
| Tabix index | https://ftp-trace.ncbi.nlm.nih.gov/ReferenceSamples/giab/release/AshkenazimTrio/HG002_NA24385_son/NISTv4.2.1/GRCh38/HG002_GRCh38_1_22_v4.2.1_benchmark.vcf.gz.tbi |
| High-confidence BED | https://ftp-trace.ncbi.nlm.nih.gov/ReferenceSamples/giab/release/AshkenazimTrio/HG002_NA24385_son/NISTv4.2.1/GRCh38/HG002_GRCh38_1_22_v4.2.1_benchmark_noinconsistent.bed |

Default download directory: `.giab-data/` at repo root (gitignored).

```bash
python scripts/run_giab_benchmark.py --download-only
python scripts/run_giab_benchmark.py --test-a
python scripts/run_giab_benchmark.py --test-b --per-chromosome
```
