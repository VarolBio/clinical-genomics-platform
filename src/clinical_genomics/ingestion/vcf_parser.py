"""Parse VCF records into structured variant dicts."""

from __future__ import annotations

import gzip
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

_SYMBOLIC_ALT = re.compile(r"^<[^>]+>$")


@dataclass(frozen=True)
class RawVcfVariant:
    chrom: str
    pos: int
    ref: str
    alt: str
    qual: str | None
    filter: str | None
    info: dict[str, str]
    format_fields: dict[str, str]
    sample_fields: dict[str, dict[str, str]]


@dataclass(frozen=True)
class VcfAlleleRecord:
    """One biallelic allele from a VCF row (multi-allelic sites are split)."""

    variant: RawVcfVariant
    vcf_line_index: int
    is_multi_allelic_source: bool = False
    multi_allelic_index: int = 0
    is_symbolic: bool = False


def _open_vcf(path: Path):
    if str(path).endswith(".gz"):
        return gzip.open(path, "rt")
    return open(path)


def _parse_info(info_str: str) -> dict[str, str]:
    if info_str == ".":
        return {}
    result: dict[str, str] = {}
    for part in info_str.split(";"):
        if "=" in part:
            key, value = part.split("=", 1)
            result[key] = value
        else:
            result[part] = "true"
    return result


def _parse_format(format_keys: str, sample_values: str) -> dict[str, str]:
    keys = format_keys.split(":")
    values = sample_values.split(":")
    return dict(zip(keys, values, strict=False))


def _is_symbolic_alt(alt: str) -> bool:
    return bool(_SYMBOLIC_ALT.match(alt))


def iter_vcf_alleles(path: Path | str) -> Iterator[VcfAlleleRecord]:
    """Stream biallelic alleles; split multi-allelic rows; never silently skip."""
    vcf_path = Path(path)
    line_index = 0
    with _open_vcf(vcf_path) as handle:
        sample_names: list[str] = []
        for line in handle:
            if line.startswith("##"):
                continue
            if line.startswith("#CHROM"):
                header_parts = line.rstrip().split("\t")
                sample_names = header_parts[9:]
                continue

            line_index += 1
            parts = line.rstrip().split("\t")
            if len(parts) < 8:
                continue

            chrom, pos_str, _id, ref, alt_field, qual, filt = parts[:7]
            info_str = parts[7]
            chrom = chrom.removeprefix("chr")
            pos = int(pos_str)
            info = _parse_info(info_str)

            format_fields: dict[str, str] = {}
            sample_fields: dict[str, dict[str, str]] = {}
            if len(parts) > 8 and parts[8] != ".":
                format_keys = parts[8]
                for sample_name, sample_value in zip(sample_names, parts[9:], strict=False):
                    format_fields = _parse_format(format_keys, sample_value)
                    sample_fields[sample_name] = format_fields

            alts = alt_field.split(",")
            multi = len(alts) > 1

            for idx, alt in enumerate(alts):
                # Never silently skip alleles. Even unsupported forms must be counted
                # and later surfaced as UNMONITORED by the canonical normalizer.
                symbolic = alt in {"*", "."} or _is_symbolic_alt(alt)
                raw = RawVcfVariant(
                    chrom=chrom,
                    pos=pos,
                    ref=ref,
                    alt=alt,
                    qual=qual if qual != "." else None,
                    filter=filt if filt != "." else None,
                    info={**info, "symbolic": "true"} if symbolic else info,
                    format_fields=format_fields,
                    sample_fields=sample_fields,
                )
                yield VcfAlleleRecord(
                    variant=raw,
                    vcf_line_index=line_index,
                    is_multi_allelic_source=multi,
                    multi_allelic_index=idx,
                    is_symbolic=symbolic,
                )


def parse_vcf(path: Path | str) -> Iterator[RawVcfVariant]:
    """Stream biallelic variants (multi-allelic sites split; symbolic alleles included)."""
    for record in iter_vcf_alleles(path):
        yield record.variant
