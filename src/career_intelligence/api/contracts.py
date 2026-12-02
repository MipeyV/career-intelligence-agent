"""Explicit browser projections. Configuration and raw storage objects are never responses."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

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
    code: Literal[
        "access_denied",
        "invalid_request",
        "not_found",
        "unavailable",
        "catalog_missing",
        "editing_disabled",
        "profile_conflict",
        "invalid_criteria",
        "proposal_expired",
        "action_uncertain",
        "refilter_failed",
    ]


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
    mode: Literal["local_read_only", "local_profile_editor"] = "local_read_only"
    search_editing: bool = False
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


Criterion = Annotated[str, Field(min_length=1, max_length=120, pattern=r"^[^\r\n]+$")]
Handle = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{32}$")]


class SearchValues(StructuredModel):
    roles: Annotated[list[Criterion], Field(min_length=1, max_length=20)]
    locations: Annotated[list[Criterion], Field(max_length=20)]
    levels: Annotated[list[Criterion], Field(max_length=20)]

    @model_validator(mode="after")
    def exact_unique_values(self):
        for values in (self.roles, self.locations, self.levels):
            if len(set(values)) != len(values) or any(value != value.strip() for value in values):
                raise ValueError("Criteria must be distinct and trimmed")
        return self


class SearchVocabulary(StructuredModel):
    roles: list[str]
    locations: list[str]
    levels: list[str]


class SearchStart(StructuredModel):
    message: Annotated[str, Field(max_length=2000)] = ""
    questions: bool = False
    replace_id: Handle | None = None


class SearchMessage(StructuredModel):
    revision: Annotated[int, Field(ge=0, le=100)]
    message: Annotated[str, Field(min_length=1, max_length=2000)]
    questions: bool = False


class SearchPreviewRequest(StructuredModel):
    revision: Annotated[int, Field(ge=0, le=100)]
    values: SearchValues


class SearchConfirm(StructuredModel):
    revision: Annotated[int, Field(ge=0, le=100)]
    preview_id: Handle
    confirmed: Literal[True]

    @field_validator("confirmed", mode="before")
    @classmethod
    def affirmative_boolean(cls, value):
        if type(value) is not bool or value is not True:
            raise ValueError("Explicit confirmation required")
        return value


class SearchRefilter(StructuredModel):
    revision: Annotated[int, Field(ge=0, le=100)]


class SearchDraft(StructuredModel):
    draft_id: str
    revision: int
    values: SearchValues
    current: SearchValues
    vocabulary: SearchVocabulary
    turns: int
    status: Literal[
        "draft",
        "proposed",
        "blocked",
        "unrecognized",
        "preview",
        "saved",
        "refiltered",
        "uncertain",
    ]
    preview_id: str | None
    question: Literal["role", "location", "level"] | None
