"""Optional Anthropic Claude adapter."""

from __future__ import annotations

from clinical_genomics.communication.llm.base import LLMClient


class AnthropicLLMClient(LLMClient):
    def __init__(self, model: str = "claude-sonnet-4-20250514", api_key: str | None = None) -> None:
        import os

        self.model = model
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        if not self.api_key:
            raise ValueError("ANTHROPIC_API_KEY is required for AnthropicLLMClient")

    @property
    def provider_name(self) -> str:
        return f"anthropic:{self.model}"

    def complete(self, system: str, user: str) -> str:
        import anthropic

        client = anthropic.Anthropic(api_key=self.api_key)
        message = client.messages.create(
            model=self.model,
            max_tokens=1024,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        return message.content[0].text
