"""Command-line interface."""

from __future__ import annotations

import json
from pathlib import Path

import click

from clinical_genomics import __version__
from clinical_genomics.evidence.annotator import annotate_variant
from clinical_genomics.ingestion.pipeline import ingest_vcf
from clinical_genomics.models import GenomeBuild, VariantRecord
from clinical_genomics.registry.db import init_db, save_case, save_evidence_snapshot
from clinical_genomics.monitor.cli import monitor_group
from clinical_genomics.communication.cli import communicate_group
from clinical_genomics.workflow.cli import serve_cmd, workflow_group


@click.group()
@click.version_option(__version__)
def main() -> None:
    """Clinical genomics platform — variant registry and monitoring."""


main.add_command(monitor_group)
main.add_command(communicate_group)
main.add_command(workflow_group)
main.add_command(serve_cmd)


@main.command("init-db")
@click.option("--database-url", envvar="DATABASE_URL", help="SQLAlchemy database URL")
def init_db_cmd(database_url: str | None) -> None:
    """Create registry tables."""
    init_db(database_url)
    click.echo("Registry schema initialized.")


@main.command("ingest-vcf")
@click.argument("vcf_path", type=click.Path(exists=True, path_type=Path))
@click.option("--case-id", required=True, help="Internal case identifier")
@click.option("--subject-id", required=True, help="Patient/subject identifier")
@click.option(
    "--genome-build",
    type=click.Choice(["GRCh37", "GRCh38"], case_sensitive=False),
    default="GRCh38",
)
@click.option("--save/--no-save", default=False, help="Persist to PostgreSQL registry")
@click.option("--database-url", envvar="DATABASE_URL", help="SQLAlchemy database URL")
@click.option("--output", "-o", type=click.Path(path_type=Path), help="Write JSON case bundle")
def ingest_vcf_cmd(
    vcf_path: Path,
    case_id: str,
    subject_id: str,
    genome_build: str,
    save: bool,
    database_url: str | None,
    output: Path | None,
) -> None:
    """Parse, normalize, and assign VRS IDs to variants in a VCF."""
    build = GenomeBuild(genome_build)
    case = ingest_vcf(vcf_path, case_id=case_id, subject_id=subject_id, genome_build=build)

    payload = case.model_dump(mode="json")
    if output:
        output.write_text(json.dumps(payload, indent=2))
        click.echo(f"Wrote case bundle to {output}")

    click.echo(f"Ingested {len(case.variants)} variant(s) for case {case_id}")
    for variant in case.variants:
        click.echo(f"  {variant.chrom}:{variant.pos} {variant.ref}>{variant.alt}  VRS={variant.vrs_id}")

    if save:
        init_db(database_url)
        save_case(case, database_url)
        click.echo("Saved to registry.")


@main.command("annotate")
@click.option("--vcf", "vcf_path", type=click.Path(exists=True, path_type=Path), help="VCF to ingest and annotate")
@click.option("--case-id", help="Case ID when using --vcf")
@click.option("--subject-id", help="Subject ID when using --vcf")
@click.option("--case-json", type=click.Path(exists=True, path_type=Path), help="Existing case JSON from ingest-vcf")
@click.option(
    "--genome-build",
    type=click.Choice(["GRCh37", "GRCh38"], case_sensitive=False),
    default="GRCh38",
)
@click.option("--skip-remote", is_flag=True, help="Skip external API calls (ACMG on empty evidence only)")
@click.option("--save/--no-save", default=False, help="Persist evidence snapshots to PostgreSQL")
@click.option("--database-url", envvar="DATABASE_URL", help="SQLAlchemy database URL")
@click.option("--output", "-o", type=click.Path(path_type=Path), help="Write annotated evidence JSON")
def annotate_cmd(
    vcf_path: Path | None,
    case_id: str | None,
    subject_id: str | None,
    case_json: Path | None,
    genome_build: str,
    skip_remote: bool,
    save: bool,
    database_url: str | None,
    output: Path | None,
) -> None:
    """Join VEP/gnomAD/ClinVar evidence and evaluate ACMG criteria for each variant."""
    variants: list[VariantRecord] = []
    resolved_case_id = case_id

    if case_json:
        payload = json.loads(case_json.read_text())
        resolved_case_id = payload.get("case_id")
        variants = [VariantRecord.model_validate(v) for v in payload.get("variants", [])]
    elif vcf_path:
        if not case_id or not subject_id:
            raise click.UsageError("--case-id and --subject-id are required with --vcf")
        case = ingest_vcf(
            vcf_path,
            case_id=case_id,
            subject_id=subject_id,
            genome_build=GenomeBuild(genome_build),
        )
        variants = case.variants
        resolved_case_id = case_id
    else:
        raise click.UsageError("Provide --vcf or --case-json")

    bundles = []
    for variant in variants:
        bundle = annotate_variant(variant, skip_remote=skip_remote)
        bundles.append(bundle.model_dump(mode="json"))
        _print_evidence_summary(variant, bundle)

        if save:
            init_db(database_url)
            save_evidence_snapshot(bundle, case_id=resolved_case_id, database_url=database_url)

    if output:
        output.write_text(json.dumps(bundles, indent=2))
        click.echo(f"Wrote evidence bundles to {output}")

    if save:
        click.echo("Evidence snapshots saved.")


def _print_evidence_summary(variant: VariantRecord, bundle) -> None:
    click.echo(f"\n{variant.chrom}:{variant.pos} {variant.ref}>{variant.alt}  VRS={variant.vrs_id}")
    if variant.gene_symbol or (bundle.vep and bundle.vep.transcripts):
        gene = variant.gene_symbol or (bundle.vep.transcripts[0].gene_symbol if bundle.vep else None)
        click.echo(f"  Gene: {gene}")
    if bundle.gnomad and bundle.gnomad.allele_frequency is not None:
        click.echo(f"  gnomAD AF: {bundle.gnomad.allele_frequency:.2e}")
    if bundle.clinvar and bundle.clinvar.assertions:
        sigs = [a.clinical_significance for a in bundle.clinvar.assertions if a.clinical_significance]
        if sigs:
            click.echo(f"  ClinVar: {', '.join(sigs[:3])}")
    if bundle.acmg:
        fired = [c.code for c in bundle.acmg.criteria if c.fired]
        click.echo(f"  ACMG fired: {', '.join(fired) if fired else '(none)'}")
        if bundle.acmg.draft_classification:
            click.echo(f"  Draft tier: {bundle.acmg.draft_classification.value} ({bundle.acmg.draft_classification_rationale})")
    if bundle.errors:
        click.echo(f"  Warnings: {'; '.join(bundle.errors)}")
