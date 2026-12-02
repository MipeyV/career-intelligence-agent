"""Explicit browser projections. Configuration and raw storage objects are never responses."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from career_intelligence.shared.description import DescriptionView
from career_intelligence.shared.opportunities import Availability, DecisionState, OpportunityReason
from career_intelligence.shared.validation import StructuredModel


class BrowserQuery(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    search: Annotated[str, Field(max_length=120)] = ""
    company: Annotated[str, Field(max_length=120)] = ""
    availability: Availability | None = None
    decision: DecisionState | Literal["profile", "all"] = "profile"
    page: Annotated[int, Field(ge=1, le=10000)] = 1
    page_size: Annotated[int, Field(ge=1, le=50)] = 20
    selected_id: Annotated[str, Field(max_length=100)] | None = None


class SafeError(StructuredModel):
    code: Literal["access_denied", "invalid_request", "not_found", "unavailable", "catalog_missing"]


class SessionReady(StructuredModel):
    ready: Literal[True] = True
    context_id: str


class PreferencesView(StructuredModel):
    target_roles: tuple[str, ...]
    locations: tuple[str, ...]
    desired_levels: tuple[str, ...]
    availability: str | None


class SourceView(StructuredModel):
    company: str
    provider: str
    supported: bool
    enabled: bool


class Capabilities(StructuredModel):
    contract_version: Literal[1] = 1
    mode: Literal["local_read_only"] = "local_read_only"
    onboarding: Literal["unknown"] = "unknown"
    preferences: PreferencesView
    sources: tuple[SourceView, ...]


class SourceObservation(StructuredModel):
    status: Literal["complete", "partial", "failed", "storage_failed"]
    completed_at: str | None
    last_complete_at: str | None


class OpportunityView(StructuredModel):
    job_id: str
    revision: int
    company: str
    title: str
    location: str | None
    availability: Availability
    decision: DecisionState
    first_seen: str
    last_seen: str
    description: str | None
    description_truncated: bool
    description_view: DescriptionView | None
    application_url: str | None
    reasons: tuple[OpportunityReason, ...]
    title_word_overlap: bool | None


class OpportunitiesView(StructuredModel):
    total: int
    page: int
    page_size: int
    decisions: dict[str, int]
    scope_decisions: dict[str, int]
    scope_reasons: dict[str, int]
    company_count: int
    availability: dict[str, int]
    items: tuple[OpportunityView, ...]
    selected: OpportunityView | None
    sources: tuple[SourceObservation, ...]
    source_count: int
