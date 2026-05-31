"""Parse VCF records into structured variant dicts."""

from __future__ import annotations

import gzip
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator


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


def parse_vcf(path: Path | str) -> Iterator[RawVcfVariant]:
    """Stream variants from a VCF (optionally gzipped). Skips non-SNV/indel rows with multiple alts."""
    vcf_path = Path(path)
    with _open_vcf(vcf_path) as handle:
        sample_names: list[str] = []
        for line in handle:
            if line.startswith("##"):
                continue
            if line.startswith("#CHROM"):
                header_parts = line.rstrip().split("\t")
                sample_names = header_parts[9:]
                continue

            parts = line.rstrip().split("\t")
            if len(parts) < 8:
                continue

            chrom, pos_str, _id, ref, alt_field, qual, filt = parts[:7]
            info_str = parts[7]
            alts = alt_field.split(",")
            if len(alts) != 1:
                # Phase 2: single-alt only; multi-allelic sites need splitting
                continue

            alt = alts[0]
            if alt in {"*", "."}:
                continue

            format_fields: dict[str, str] = {}
            sample_fields: dict[str, dict[str, str]] = {}
            if len(parts) > 8 and parts[8] != ".":
                format_keys = parts[8]
                for sample_name, sample_value in zip(sample_names, parts[9:], strict=False):
                    format_fields = _parse_format(format_keys, sample_value)
                    sample_fields[sample_name] = format_fields

            yield RawVcfVariant(
                chrom=chrom.removeprefix("chr"),
                pos=int(pos_str),
                ref=ref,
                alt=alt,
                qual=qual if qual != "." else None,
                filter=filt if filt != "." else None,
                info=_parse_info(info_str),
                format_fields=format_fields,
                sample_fields=sample_fields,
            )
