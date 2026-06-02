# Data handling and privacy posture (pre-production)

**Status:** Demo / pilot planning document — **not** a HIPAA BAA, DPA, or legal agreement.

This describes **how we intend to handle data** in a first partner shadow pilot. Production controls would be finalized with your compliance team before identifiable data is ingested.

---

## Principles

1. **Minimum necessary** — variant coordinates and classifications first; identifiers only if required and contracted.
2. **Human gate** — no automated patient outreach without explicit counselor action.
3. **Auditability** — who viewed, approved, rejected, or logged send for every case.
4. **Honest labeling** — demo shortcuts (SQLite, local disk, template drafts) are not hidden as production-grade.

---

## Data categories

| Category | Examples | Pilot default |
|----------|----------|---------------|
| **Variant technical data** | chrom, pos, ref, alt, genome build, gene, VRS ID | Required |
| **Classification snapshots** | ClinVar sig at sign-out; current ClinVar sig | Required |
| **Case linkage** | Internal lab accession, study ID | Pseudonymous ID only |
| **PHI** | Name, MRN, DOB, address | **Not collected in phase 1 shadow** unless separately agreed |

---

## Current demo environment (v0.5.0)

| Aspect | Today (local demo) | Production pilot (to be designed with partner) |
|--------|-------------------|-----------------------------------------------|
| **Storage** | SQLite file on developer machine | Managed Postgres or partner-approved cloud |
| **Encryption at rest** | OS-level only | AES-256, KMS-managed keys |
| **Encryption in transit** | HTTPS for external APIs (ClinVar, VEP) | TLS 1.2+ everywhere |
| **Access control** | None (single user) | SSO, role-based (counselor / admin / read-only) |
| **Hosting** | Laptop | Partner VPC, BAA-covered region, or on-prem agent |
| **Backups** | Manual | Automated, retention policy |
| **Audit logs** | SQLite tables (`workflow_audit_log`, etc.) | Append-only, exportable, retained per policy |

---

## Ingestion (pilot)

1. Partner provides **encrypted export** (SFTP, secure bucket, or physical media per policy).
2. Variants normalized to **GRCh38** (or liftover documented).
3. Variants that **cannot be normalized** are stored as **UNMONITORED** and reported loudly — never silently dropped.
4. Baseline evidence snapshot taken at ingest (sign-out classification).
5. Monitor compares baseline to **current** public ClinVar (or agreed archive).

---

## Who can access what

| Role | Access |
|------|--------|
| **Counselor** | Review queue, cases assigned to their site, approve/reject, edit drafts |
| **Admin** | User management, gene list config, audit export |
| **Platform engineering** | Break-glass only under contract; preferably no PHI in engineering environments |

Shadow pilot: counselors may use **de-identified** case IDs only.

---

## Patient recontact preferences

The platform **does not** override clinic policy. In production design:

- Recontact flags (yes/no/unknown) per case or patient preference table.
- Send action blocked unless counselor confirms + audit records actor.
- No marketing or automated messaging without separate consent workflow.

Phase 1: **no send** to real patients unless explicitly agreed as manual process outside the tool.

---

## Subprocessors (external services)

Monitor and annotate may call:

| Service | Purpose | Data sent |
|---------|---------|-----------|
| **NCBI ClinVar (E-utilities)** | Current classifications | Coordinates, not patient ID |
| **Ensembl VEP** (if enabled) | Gene/consequence | Variant coordinates |
| **gnomAD** (if enabled) | Population frequency | Variant coordinates |

Contracts and BAAs for subprocessors would be mapped in production; shadow pilot can use **public APIs only** with de-identified variants.

---

## Retention and deletion

| Item | Pilot proposal |
|------|----------------|
| **Variant registry** | Retain for study duration + 90 days, then delete unless extended |
| **Audit logs** | Retain per partner policy (often 6–7 years for clinical QC — to agree) |
| **Draft text** | Delete with case or de-identify for research only with consent |

Partner may request **full deletion** of pilot database at end — we will provide written confirmation.

---

## Incident response (pre-production commitment)

- Notify partner within **72 hours** of confirmed unauthorized access to pilot data.
- Preserve audit logs for investigation.
- No punitive restriction on partner terminating pilot if breach suspected.

Formal IRB / legal review is **partner’s responsibility** for their data; we support security questionnaire and architecture review.

---

## What we need from your compliance team

1. Approved data elements for shadow pilot (PHI yes/no).
2. Hosting constraint (cloud region, on-prem only, etc.).
3. Whether ClinVar/VEP external calls are acceptable for de-identified coordinates.
4. Retention and deletion requirements.

---

*This document supports pilot planning only. Execute a formal BAA/DPA and security assessment before production PHI.*
