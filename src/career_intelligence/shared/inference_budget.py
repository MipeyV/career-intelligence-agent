"""Reservation accounting, deliberately distinct from actual model usage and price."""

from typing import Annotated, Literal

from pydantic import Field

from career_intelligence.shared.analysis_cache import Digest
from career_intelligence.shared.validation import StructuredModel


class BudgetUsage(StructuredModel):
    window_id: str
    policy_sha256: Digest
    max_calls: Annotated[int, Field(ge=0, le=1_000_000)]
    max_reserved_output_tokens: Annotated[int, Field(ge=0, le=1_000_000_000_000)]
    calls_reserved: Annotated[int, Field(ge=0, le=1_000_000)]
    output_tokens_reserved: Annotated[int, Field(ge=0, le=1_000_000_000_000)]
    status: Literal["not_started", "active", "policy_mismatch"]


class BudgetCharge(StructuredModel):
    kind: Literal["extraction", "matching"]
    request_sha256: Digest
    output_tokens: Annotated[int, Field(ge=1, le=32768)]


class BudgetReport(StructuredModel):
    schema_version: Literal[1] = 1
    window_id: str
    policy_sha256: Digest
    state: Literal[
        "not_used",
        "reserved",
        "returned",
        "failed",
        "cancelled",
        "exhausted",
        "unavailable",
        "recording_failed",
    ] = "not_used"
    reason: (
        Literal["call_limit", "output_limit", "policy_mismatch", "storage_error", "invalid_request"]
        | None
    ) = None
    reservation_id: str | None = None
    reserved_output_tokens: int = 0
    usage: BudgetUsage | None = None
    actual_input_tokens: None = None
    actual_output_tokens: None = None
    actual_cost: None = None
