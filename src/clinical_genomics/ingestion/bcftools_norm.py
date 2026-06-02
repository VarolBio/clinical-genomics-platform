"""bcftools norm integration for left-aligned canonical variants."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from clinical_genomics.ingestion.normalizer import NormalizedVariant, normalize_variant
from clinical_genomics.ingestion.vcf_parser import RawVcfVariant
from clinical_genomics.models import GenomeBuild

# GRCh38 chrom lengths (sufficient for bcftools header validation).
_GRCH38_CONTIG_LENGTHS: dict[str, int] = {
    "1": 248388328,
    "2": 242696752,
    "3": 198295559,
    "4": 190214555,
    "5": 181538259,
    "6": 170805979,
    "7": 159345973,
    "8": 145138636,
    "9": 138394717,
    "10": 133797422,
    "11": 135086622,
    "12": 133275309,
    "13": 114364328,
    "14": 107043718,
    "15": 101991189,
    "16": 90338345,
    "17": 83257441,
    "18": 80373285,
    "19": 58617616,
    "20": 64444167,
    "21": 46709983,
    "22": 50818468,
    "X": 156040895,
    "Y": 57227415,
    "M": 16569,
    "MT": 16569,
}

_SYMBOLIC_ALT = re.compile(r"^<[^>]+>$")


class BcftoolsRequiredError(RuntimeError):
    """Raised when bcftools is required but missing or normalization did not use it."""


@dataclass(frozen=True)
class NormResult:
    variant: NormalizedVariant
    method: str  # "bcftools" | "python"


def _chrom_key(chrom: str) -> str:
    return chrom.removeprefix("chr")


def _contig_length(chrom: str) -> int:
    key = _chrom_key(chrom)
    if key not in _GRCH38_CONTIG_LENGTHS:
        raise ValueError(f"Unknown contig for bcftools header: {chrom}")
    return _GRCH38_CONTIG_LENGTHS[key]


def _write_single_variant_vcf(path: Path, chrom: str, pos: int, ref: str, alt: str) -> None:
    c = _chrom_key(chrom)
    length = _contig_length(c)
    path.write_text(
        "\n".join(
            [
                "##fileformat=VCFv4.2",
                f"##contig=<ID={c},length={length}>",
                "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO",
                f"{c}\t{pos}\t.\t{ref}\t{alt}\t.\tPASS\t.",
                "",
            ]
        )
    )


def _reference_fasta(genome_build: GenomeBuild) -> Path | None:
    raw = os.environ.get("REFERENCE_FASTA", "").strip()
    if not raw:
        return None
    path = Path(raw)
    if not path.is_file():
        raise FileNotFoundError(f"REFERENCE_FASTA not found: {path}")
    return path


def is_non_anchored_representation(ref: str, alt: str) -> bool:
    """True when ref/alt use VCF placeholder '-' (invalid for ClinVar coordinate search)."""
    return ref == "-" or alt == "-"


def _parse_vcf_variant(path: Path) -> NormalizedVariant:
    """Read first data row from bcftools norm output (already left-aligned)."""
    for line in path.read_text().splitlines():
        if line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) < 5:
            continue
        chrom, pos_s, _, ref, alt = parts[0], parts[1], parts[2], parts[3], parts[4]
        return NormalizedVariant(
            chrom=_chrom_key(chrom),
            pos=int(pos_s),
            ref=ref,
            alt=alt.split(",")[0],
        )
    raise ValueError(f"No variant row in {path}")


def _run_bcftools_norm(input_vcf: Path, output_vcf: Path, *, fasta: Path | None) -> None:
    bcftools = shutil.which("bcftools")
    if bcftools is None:
        raise FileNotFoundError("bcftools not found on PATH")

    cmd = [bcftools, "norm", "-m-", "-f", str(fasta) if fasta else "-", "-o", str(output_vcf), str(input_vcf)]
    if fasta is None:
        cmd = [bcftools, "norm", "-m-", "-o", str(output_vcf), str(input_vcf)]

    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr or proc.stdout or "bcftools norm failed")


def normalize_with_bcftools(
    chrom: str,
    pos: int,
    ref: str,
    alt: str,
    *,
    genome_build: GenomeBuild,
    reference_fasta: Path | None = None,
    require_bcftools: bool = False,
) -> NormResult:
    """Normalize a single variant with bcftools norm (-m-); optional Python fallback for dev."""
    # Symbolic / placeholder alleles are out of scope for this small-variant normalizer.
    # They must be surfaced as UNMONITORED by callers, never dropped.
    if alt in {"*", "."} or _SYMBOLIC_ALT.match(alt):
        raise BcftoolsRequiredError(f"Unsupported symbolic/placeholder ALT={alt!r}")
    raw = RawVcfVariant(
        chrom=chrom, pos=pos, ref=ref, alt=alt, qual=None, filter="PASS", info={}, format_fields={}, sample_fields={}
    )
    python_norm = normalize_variant(raw)

    bcftools = shutil.which("bcftools")
    if bcftools is None:
        if require_bcftools:
            raise BcftoolsRequiredError(
                "bcftools not found on PATH — benchmark runs require bcftools norm (install via brew/apt)."
            )
        return NormResult(variant=python_norm, method="python")

    fasta = reference_fasta or _reference_fasta(genome_build)
    if require_bcftools and fasta is None and (alt == "-" or ref == "-"):
        raise BcftoolsRequiredError(
            "REFERENCE_FASTA is required for VCF deletion placeholders (ALT='-' or REF='-') "
            "in benchmark mode — set REFERENCE_FASTA to a GRCh38 fasta."
        )

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        in_vcf = tmp_path / "in.vcf"
        out_vcf = tmp_path / "out.vcf"
        _write_single_variant_vcf(in_vcf, chrom, pos, ref, alt)
        try:
            _run_bcftools_norm(in_vcf, out_vcf, fasta=fasta)
            normalized = _parse_vcf_variant(out_vcf)
            if is_non_anchored_representation(normalized.ref, normalized.alt):
                if require_bcftools:
                    raise BcftoolsRequiredError(
                        f"bcftools left non-anchored representation {normalized.ref}>{normalized.alt} "
                        f"at {chrom}:{pos} — set REFERENCE_FASTA for indel anchoring."
                    )
            elif require_bcftools or not is_non_anchored_representation(normalized.ref, normalized.alt):
                return NormResult(variant=normalized, method="bcftools")
        except BcftoolsRequiredError:
            raise
        except (FileNotFoundError, RuntimeError, ValueError) as exc:
            if require_bcftools:
                raise BcftoolsRequiredError(f"bcftools norm failed: {exc}") from exc

    if require_bcftools:
        raise BcftoolsRequiredError("bcftools norm did not produce a usable biallelic record")
    return NormResult(variant=python_norm, method="python")


def bcftools_version() -> str:
    """Return bcftools version string or raise if missing."""
    bcftools = shutil.which("bcftools")
    if bcftools is None:
        raise BcftoolsRequiredError("bcftools not found on PATH")
    proc = subprocess.run([bcftools, "--version"], capture_output=True, text=True, check=True)
    return proc.stdout.splitlines()[0].strip()
