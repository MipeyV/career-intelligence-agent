"""Strict provider-reported counters, separate from model text and independent measurement."""

from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from career_intelligence.shared.validation import StructuredModel

MAX_REPORTED_TOKENS = 1_000_000_000_000
ReportedTokens = Annotated[int, Field(ge=0, le=MAX_REPORTED_TOKENS)]
TokenSum = Annotated[int, Field(ge=0, le=1_000_000_000_000_000_000)]


class ProviderUsage(StructuredModel):
    schema_version: Literal[1] = 1
    source: Literal["ollama_api_chat"] = "ollama_api_chat"
    status: Literal["complete", "partial", "missing", "invalid"]
    input_tokens: ReportedTokens | None = None
    output_tokens: ReportedTokens | None = None
    response_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]

    @model_validator(mode="after")
    def consistent_counters(self) -> Self:
        known = int(self.input_tokens is not None) + int(self.output_tokens is not None)
        if (
            (self.status == "complete" and known != 2)
            or (self.status == "partial" and known != 1)
            or (self.status in {"missing", "invalid"} and known != 0)
        ):
            raise ValueError("usage status does not match its known counters")
        return self
