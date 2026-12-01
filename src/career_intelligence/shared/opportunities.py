"""Bounded read-only opportunity query and presentation contracts."""

from typing import Annotated, Literal

from pydantic import Field

from career_intelligence.shared.description import DescriptionView
from career_intelligence.shared.validation import StructuredModel

Availability = Literal["listed", "uncertain", "removed_from_source"]
DecisionState = Literal["keep", "review", "exclude", "not_current"]


class OpportunityReadError(RuntimeError):
    """Safe query failure, without private values or database exception details."""


class OpportunityQuery(StructuredModel):
    search: Annotated[str, Field(max_length=120)] = ""
    search_mode: Literal["phrase", "words"] = "phrase"
    company: Annotated[str, Field(max_length=120)] = ""
    availability: Availability | None = None
    decision: DecisionState | Literal["profile"] | None = None
    page: Annotated[int, Field(ge=1, le=10000)] = 1
    page_size: Annotated[int, Field(ge=1, le=50)] = 20
    selected_id: Annotated[str, Field(max_length=100)] | None = None
    order: Literal["recorded", "discovery"] = "recorded"


class OpportunityReason(StructuredModel):
    code: str
    field: str
    evidence: str | None
    preference: str | None


class Opportunity(StructuredModel):
    job_id: str
    revision: int
    company: str
    title: str
    location: str | None
    availability: Availability
    decision: DecisionState
    first_seen: str
    last_seen: str
    description: str | None = None
    description_truncated: bool = False
    source_html: str | None = Field(default=None, exclude=True, repr=False)
    description_view: DescriptionView | None = None
    application_url: str | None = None
    reasons: tuple[OpportunityReason, ...] = ()
    title_word_overlap: bool | None = None


class SourceHealth(StructuredModel):
    source_key: str
    scope_key: str
    status: Literal["complete", "partial", "failed", "storage_failed"]
    completed_at: str | None
    last_complete_at: str | None
    run_status: str


class OpportunityPage(StructuredModel):
    total: int
    page: int
    page_size: int
    decisions: dict[str, int]
    scope_decisions: dict[str, int] = Field(default_factory=dict)
    scope_reasons: dict[str, int] = Field(default_factory=dict)
    company_count: int = 0
    availability: dict[str, int]
    items: tuple[Opportunity, ...]
    selected: Opportunity | None
    sources: tuple[SourceHealth, ...]
    source_count: int
