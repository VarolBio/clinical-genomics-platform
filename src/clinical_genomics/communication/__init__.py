"""Patient/clinician communication drafting."""

from clinical_genomics.communication.generator import generate_communication_draft
from clinical_genomics.communication.models import CommunicationDraft

__all__ = ["CommunicationDraft", "generate_communication_draft"]
