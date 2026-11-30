"""Provider-neutral structured response interface and safe errors."""

from dataclasses import dataclass
from typing import Protocol

from career_intelligence.shared.provider_usage import ProviderUsage


@dataclass(frozen=True)
class ProviderRequest:
    system: str
    content: str
    response_schema_json: str
    max_output_tokens: int


@dataclass(frozen=True)
class ProviderResponse:
    text: str
    usage: ProviderUsage | None = None


def response_text(response):
    return response.text if isinstance(response, ProviderResponse) else response


class StructuredProvider(Protocol):
    async def generate(self, request: ProviderRequest) -> str | ProviderResponse: ...


class OutputLimitError(ValueError):
    """The provider response exceeds its configured byte budget."""

    def __init__(self, *, usage: ProviderUsage | None = None):
        super().__init__("Provider response exceeds its byte budget")
        self.usage = usage


class ProviderNotInstalledError(RuntimeError):
    """The explicitly selected optional provider is not installed."""


class InvalidProviderOutputError(ValueError):
    """An incomplete or non-text provider response cannot be used as extraction."""

    def __init__(self, *, usage: ProviderUsage | None = None):
        super().__init__("Provider response is incomplete or invalid")
        self.usage = usage


class ProviderTimedOut(TimeoutError):
    def __init__(self, *, usage: ProviderUsage | None = None):
        super().__init__("Provider timed out")
        self.usage = usage


class ProviderFailed(RuntimeError):
    def __init__(self, *, usage: ProviderUsage | None = None):
        super().__init__("Provider execution failed")
        self.usage = usage


class BudgetExhaustedError(RuntimeError):
    """No call was attempted because its reservation exceeds the configured window."""


class BudgetUnavailableError(RuntimeError):
    """No call was attempted because a durable reservation could not be established."""


class BudgetGate(Protocol):
    def reserve(self, request: ProviderRequest) -> None: ...

    def finish(self, outcome: str, usage: ProviderUsage | None = None) -> None: ...
