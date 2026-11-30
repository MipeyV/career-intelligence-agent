"""Provider-neutral structured response interface and safe errors."""

from dataclasses import dataclass
from typing import Literal, Protocol, get_args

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


ProviderOutputReason = Literal[
    "unspecified",
    "generation_length",
    "generation_incomplete",
    "tool_calls",
    "non_text",
    "unsupported_encoding",
]
PROVIDER_OUTPUT_REASONS = frozenset(get_args(ProviderOutputReason))


class InvalidProviderOutputError(ValueError):
    """An incomplete or non-text provider response cannot be used as extraction."""

    def __init__(
        self, *, usage: ProviderUsage | None = None, reason: ProviderOutputReason = "unspecified"
    ):
        super().__init__("Provider response is incomplete or invalid")
        self.usage = usage
        self.reason = (
            reason if type(reason) is str and reason in PROVIDER_OUTPUT_REASONS else "unspecified"
        )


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
