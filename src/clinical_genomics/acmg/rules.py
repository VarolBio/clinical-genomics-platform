"""ACMG/AMP threshold constants (ClinGen-adjustable in production)."""

# Population frequency thresholds (Richards et al. 2015; ClinGen BA1/BS1 working groups)
BA1_AF_THRESHOLD = 0.05  # stand-alone benign if common in population
BS1_AF_THRESHOLD = 0.01  # strong benign for rare disease context (gene-specific in prod)
PM2_AF_THRESHOLD = 0.0001  # absent/rare in population databases

# Computational predictor thresholds (supporting evidence only — never sufficient alone)
REVEL_PATHOGENIC_SUPPORTING = 0.644
REVEL_BENIGN_SUPPORTING = 0.15
CADD_PATHOGENIC_SUPPORTING = 20.0
CADD_BENIGN_SUPPORTING = 10.0
SPLICEAI_PATHOGENIC_SUPPORTING = 0.2
ALPHAMISSENSE_PATHOGENIC_SUPPORTING = 0.564

LOF_CONSEQUENCES = frozenset(
    {
        "transcript_ablation",
        "splice_acceptor_variant",
        "splice_donor_variant",
        "stop_gained",
        "frameshift_variant",
        "start_lost",
    }
)

SYNONYMOUS_CONSEQUENCES = frozenset({"synonymous_variant"})

PATHOGENIC_CLINSIG_KEYWORDS = frozenset(
    {"pathogenic", "likely pathogenic", "conflicting interpretations of pathogenicity"}
)
BENIGN_CLINSIG_KEYWORDS = frozenset({"benign", "likely benign"})
