"""Evidence source HTTP clients."""

from clinical_genomics.evidence.clients.clingen import fetch_gene_diseases
from clinical_genomics.evidence.clients.clinvar import fetch_clinvar_annotation
from clinical_genomics.evidence.clients.gnomad import fetch_gnomad_frequency
from clinical_genomics.evidence.clients.vep import fetch_vep_annotation

__all__ = [
    "fetch_clinvar_annotation",
    "fetch_gene_diseases",
    "fetch_gnomad_frequency",
    "fetch_vep_annotation",
]
