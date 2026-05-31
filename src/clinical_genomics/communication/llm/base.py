"""LLM adapter base."""

from __future__ import annotations

from abc import ABC, abstractmethod


class LLMClient(ABC):
    @abstractmethod
    def complete(self, system: str, user: str) -> str:
        """Return model completion text."""

    @property
    @abstractmethod
    def provider_name(self) -> str: ...
