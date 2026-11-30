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


class BudgetExhaustedError(RuntimeError):
    """No call was attempted because its reservation exceeds the configured window."""


class BudgetUnavailableError(RuntimeError):
    """No call was attempted because a durable reservation could not be established."""


class BudgetGate(Protocol):
    def reserve(self, request: ProviderRequest) -> None: ...

    def finish(self, outcome: str) -> None: ...
