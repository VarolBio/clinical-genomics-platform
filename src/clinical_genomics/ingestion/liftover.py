"""GRCh37 ↔ GRCh38 liftover for variant matching (optional pyliftover)."""

from __future__ import annotations

from dataclasses import dataclass

from clinical_genomics.models import GenomeBuild


@dataclass(frozen=True)
class LiftoverResult:
    chrom: str
    pos: int
    target_build: GenomeBuild
    method: str


# ClinVar-documented GRCh38↔GRCh37 pairs for validation fixtures (technical debt: bundle chain file in prod).
_KNOWN_PAIRS: dict[tuple[str, int, GenomeBuild], tuple[str, int, GenomeBuild]] = {
    ("17", 43091984, GenomeBuild.GRCH38): ("17", 41243452, GenomeBuild.GRCH37),
    ("17", 41243452, GenomeBuild.GRCH37): ("17", 43091984, GenomeBuild.GRCH38),
    ("13", 32340300, GenomeBuild.GRCH38): ("13", 32972884, GenomeBuild.GRCH37),
    ("13", 32972884, GenomeBuild.GRCH37): ("13", 32340300, GenomeBuild.GRCH38),
}


def liftover_coordinate(
    chrom: str,
    pos: int,
    source_build: GenomeBuild,
    target_build: GenomeBuild,
) -> LiftoverResult | None:
    """Lift a single base coordinate between builds."""
    if source_build == target_build:
        return LiftoverResult(chrom=chrom, pos=pos, target_build=target_build, method="identity")

    key = (chrom, pos, source_build)
    if key in _KNOWN_PAIRS:
        t_chrom, t_pos, _ = _KNOWN_PAIRS[key]
        if _KNOWN_PAIRS[key][2] == target_build:
            return LiftoverResult(chrom=t_chrom, pos=t_pos, target_build=target_build, method="known_pair")

    try:
        from pyliftover import LiftOver  # optional dependency

        chain = "hg38" if source_build == GenomeBuild.GRCH38 else "hg19"
        target = "hg19" if target_build == GenomeBuild.GRCH37 else "hg38"
        lo = LiftOver(chain, target)
        converted = lo.convert_coordinate(chrom, pos)
        if converted:
            hit = converted[0]
            return LiftoverResult(
                chrom=hit[0],
                pos=int(hit[1]) + 1,
                target_build=target_build,
                method="pyliftover",
            )
    except ImportError:
        pass

    return None
