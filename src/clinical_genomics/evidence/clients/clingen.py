"""Static gene–disease associations for hereditary-cancer beachhead (Phase 3 stub).

Production: replace with ClinGen Gene-Disease Validity API + OMIM integration.
"""

from clinical_genomics.evidence.models import EvidenceSource, GeneDiseaseAssociation

# ClinGen-validity summaries for initial hereditary-cancer genes (manually curated stub).
HEREDITARY_CANCER_GENES: dict[str, list[GeneDiseaseAssociation]] = {
    "BRCA1": [
        GeneDiseaseAssociation(
            source=EvidenceSource.CLINGEN,
            gene_symbol="BRCA1",
            disease="Hereditary breast and ovarian cancer syndrome",
            moi="Autosomal dominant",
            validity="Definitive",
            external_id="CLINGEN:BRCA1-HBOC",
        ),
    ],
    "BRCA2": [
        GeneDiseaseAssociation(
            source=EvidenceSource.CLINGEN,
            gene_symbol="BRCA2",
            disease="Hereditary breast and ovarian cancer syndrome",
            moi="Autosomal dominant",
            validity="Definitive",
            external_id="CLINGEN:BRCA2-HBOC",
        ),
    ],
}


def fetch_gene_diseases(gene_symbol: str | None) -> list[GeneDiseaseAssociation]:
    if not gene_symbol:
        return []
    return list(HEREDITARY_CANCER_GENES.get(gene_symbol.upper(), []))
