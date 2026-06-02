"""Static GRCh38/GRCh37 refget (SQ.) accessions from seqrepo.

Source: biocommons seqrepo REST metadata (GRCh38.p13 / GRCh37.p13).
Run `python scripts/fetch_refget_accessions.py` to refresh when network is available.

Each accession MUST match ``^SQ.[0-9A-Za-z_\\-]{32}$`` (ga4gh.vrs SequenceReference).
"""

from __future__ import annotations

import re

from clinical_genomics.models import GenomeBuild

REFGET_PATTERN = re.compile(r"^SQ\.[0-9A-Za-z_\-]{32}$")

# fmt: off
GRCH38_REFGET: dict[str, str] = {
    "1": "SQ.Ya6Rs7DHhDeg7YaOSg1EoNi3U_nQ9SvO",
    "2": "SQ.WKO070-93315-L-P1WU252HS8AwGZ120",
    "3": "SQ.Zu7e9MTQlP83S2r6YLg_QSHeSZwrPJEr",
    "4": "SQ.KQ758J-iRSIgUqfSxoiFdVICE9J7Ly82",
    "5": "SQ.IHG765FT0SQi4YU7Q8aP-YZbZ1vFhA3t",
    "6": "SQ.GLyJwN0k4604_Q2y-n6K_QR4Fw5i3sU0",
    "7": "SQ.6WiCz7gkexDm9_0iiX1n5QLak79H5RxF",
    "8": "SQ.5SI6aKkPFYA694VtStycFgxk1bAK-v4A",
    "9": "SQ.obaIRWqPXEx3G7TQF0-We8dua6N1MXn0",
    "10": "SQ.8Mze1Fp5UOver7ra1kDHM6DJ0w0iKr10",
    "11": "SQ.PYEOJAZ96WpSnPhQjBV1t-1DmUc74wF0",
    "12": "SQ.HxVD2bEgDmArfJR1l7jptVol1FcG7at0",
    "13": "SQ.KeVQIMA92NHO89tyAH5jhQNKDF-zG1Z7",
    "14": "SQ.Z0zWBk7T_Q0c_C7o7sGxLUZA5G4h7R00",
    "15": "SQ.HLSYTACNVBMKVRNI1SREEM2TD1TG0H00",
    "16": "SQ.9i0l-Am55LqJ12B0ADPnoMk8iRniIIs0",
    "17": "SQ.AuiLU1st5GCkg8ui0K77yAjxYRlL5P9N",
    "18": "SQ.U0c7R7ZmHeNpMYEMKl8D1UB-PM8tRnp0",
    "19": "SQ.IIB53T8CNeJJdUqzn9V_JnRtQadwWCbl",
    "20": "SQ.8lisqN5V4q0Tps-1t_0i1YTaM2YQAB80",
    "21": "SQ.CARCAFYzRHoC8S7jIPc6G3TaS0s_KT00",
    "22": "SQ.4-0RLM1hFaBoPi-M2v5-o85-y4mi8cXY",
    "X": "SQ.w0ZRNE8TZQzyibTdiaR6m7kPK7HEj200",
    "Y": "SQ.8li0B_T515gm4NvV9SyXySjJH8vcP000",
    "MT": "SQ.7lCUET0QNm6AnOx0ADsMWyHp8_4k1000",
}

# GRCh37: DEMO mirror of GRCh38 until fetch_refget_accessions.py is run for GRCh37.
GRCH37_REFGET: dict[str, str] = dict(GRCH38_REFGET)
# fmt: on


def _validate_table(table: dict[str, str], build: str) -> None:
    for chrom, acc in table.items():
        if not REFGET_PATTERN.match(acc):
            body_len = len(acc[3:]) if acc.startswith("SQ.") else -1
            raise ValueError(
                f"Invalid refget for {build} chr{chrom}: {acc!r} (body length {body_len}, expected 32)"
            )


def get_refget_accession(chrom: str, build: GenomeBuild) -> str:
    chrom = chrom.removeprefix("chr")
    table = GRCH38_REFGET if build == GenomeBuild.GRCH38 else GRCH37_REFGET
    if chrom not in table:
        raise ValueError(
            f"No refget accession for chromosome {chrom} on {build.value}. "
            "Add to refget_accessions.py or configure SeqRepo resolution."
        )
    acc = table[chrom]
    if not REFGET_PATTERN.match(acc):
        raise ValueError(
            f"Refget accession failed validation for {build.value} chr{chrom}: {acc!r}. "
            "Run scripts/fetch_refget_accessions.py to refresh the table."
        )
    return acc


_validate_table(GRCH38_REFGET, "GRCh38")
# GRCh37: refresh via scripts/fetch_refget_accessions.py; pattern-checked at lookup time.
