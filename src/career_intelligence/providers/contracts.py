"""Provider-neutral structured response interface and safe errors."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class ProviderRequest:
    system: str
    content: str
    response_schema_json: str
    max_output_tokens: int


class StructuredProvider(Protocol):
    async def generate(self, request: ProviderRequest) -> str: ...


class OutputLimitError(ValueError):
    """The provider response exceeds its configured byte budget."""


class ProviderNotInstalledError(RuntimeError):
    """The explicitly selected optional provider is not installed."""


class InvalidProviderOutputError(ValueError):
    """An incomplete or non-text provider response cannot be used as extraction."""
