"""Left-align and trim variants to a canonical representation.

Production deployments should prefer `bcftools norm` (see docker/bioinformatics).
This module implements left-alignment for SNVs and indels sufficient for
registry keys and VRS assignment in development.
"""

from __future__ import annotations

from dataclasses import dataclass

from clinical_genomics.ingestion.vcf_parser import RawVcfVariant


@dataclass(frozen=True)
class NormalizedVariant:
    chrom: str
    pos: int
    ref: str
    alt: str


def _left_align(chromosome: str, pos: int, ref: str, alt: str) -> NormalizedVariant:
    """Left-align an indel by shifting against shared prefix/suffix."""
    ref = ref.upper()
    alt = alt.upper()

    if ref == alt:
        return NormalizedVariant(chrom=chromosome, pos=pos, ref=ref, alt=alt)

    # SNVs — already canonical
    if len(ref) == 1 and len(alt) == 1:
        return NormalizedVariant(chrom=chromosome, pos=pos, ref=ref, alt=alt)

    # VCF-style insertions (ref is prefix of alt) — keep anchor base for stability
    if alt.startswith(ref) and ref:
        return NormalizedVariant(chrom=chromosome, pos=pos, ref=ref, alt=alt)

    # Trim shared suffix
    while len(ref) > 0 and len(alt) > 0 and ref[-1] == alt[-1]:
        ref = ref[:-1]
        alt = alt[:-1]

    # Trim shared prefix, adjusting position
    while len(ref) > 0 and len(alt) > 0 and ref[0] == alt[0]:
        ref = ref[1:]
        alt = alt[1:]
        pos += 1

    if not ref:
        ref = "-"
    if not alt:
        alt = "-"

    return NormalizedVariant(chrom=chromosome, pos=pos, ref=ref, alt=alt)


def normalize_variant(raw: RawVcfVariant) -> NormalizedVariant:
    """Normalize a raw VCF row."""
    return _left_align(raw.chrom, raw.pos, raw.ref, raw.alt)


def normalize_sequence_allele(ref: str, alt: str) -> tuple[str, str]:
    """Return ref/alt suitable for VRS SequenceReference alleles (no '-' placeholders)."""
    if ref == "-":
        ref = ""
    if alt == "-":
        alt = ""
    return ref, alt
