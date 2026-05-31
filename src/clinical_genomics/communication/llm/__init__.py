"""LLM adapters for evidence-only drafting."""

from clinical_genomics.communication.llm.base import LLMClient
from clinical_genomics.communication.llm.template import TemplateLLMClient

__all__ = ["LLMClient", "TemplateLLMClient"]


def get_llm_client(provider: str = "auto") -> LLMClient:
    """Return LLM client: template (default), anthropic if key present, or explicit provider."""
    if provider == "template":
        return TemplateLLMClient()
    if provider == "anthropic":
        from clinical_genomics.communication.llm.anthropic import AnthropicLLMClient

        return AnthropicLLMClient()
    if provider == "auto":
        import os

        if os.environ.get("ANTHROPIC_API_KEY"):
            from clinical_genomics.communication.llm.anthropic import AnthropicLLMClient

            return AnthropicLLMClient()
        return TemplateLLMClient()
    raise ValueError(f"Unknown LLM provider: {provider}")
