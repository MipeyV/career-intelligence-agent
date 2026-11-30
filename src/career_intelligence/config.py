"""Validated local configuration. Loading never creates state or makes HTTP requests."""

from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Literal, Self
from urllib.parse import urlsplit

from pydantic import Field, field_validator, model_validator

from career_intelligence.shared.dates import date_bounds, status_date
from career_intelligence.shared.hashing import canonical_hash
from career_intelligence.shared.validation import ConfigModel, ConfigurationError
from career_intelligence.shared.yaml import load_model

Text = Annotated[str, Field(min_length=1)]
Key = Annotated[str, Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")]
PositiveNumber = Annotated[float, Field(gt=0, allow_inf_nan=False)]
NonnegativeNumber = Annotated[float, Field(ge=0, allow_inf_nan=False)]
ConfigPath = Annotated[Path, Field(strict=False)]
ProfileFieldReference = Annotated[
    str,
    Field(
        max_length=256,
        pattern=(
            r"^(education|experience|skills|languages|work_authorizations|projects|preferences)"
            r"(?:\.(?:[a-z][a-z_]*|0|[1-9][0-9]*))*$"
        ),
    ),
]


class Education(ConfigModel):
    institution: Text
    degree: Text
    field: Text | None = None
    expected_graduation: Text | None = None
    completed: bool | None = None
    completion_date: Text | None = None
    status_as_of: Text | None = None
    evidence: list[Text] = Field(default_factory=list)

    @field_validator("expected_graduation", "completion_date")
    @classmethod
    def validate_graduation(cls, value: str | None) -> str | None:
        if value is not None:
            date_bounds(value)
        return value

    @model_validator(mode="after")
    def validate_completion(self) -> Self:
        if self.completed is None:
            if self.completion_date is not None or self.status_as_of is not None:
                raise ValueError("completion metadata needs an explicit completed status")
            return self
        known_on = status_date(self.status_as_of)
        if not self.evidence:
            raise ValueError("an explicit completion status requires evidence")
        if self.completion_date is not None:
            if self.completed is not True:
                raise ValueError("a completion date requires completed true")
            if date_bounds(self.completion_date)[0] > known_on:
                raise ValueError("completion cannot follow its status attestation")
        return self


class Experience(ConfigModel):
    employer: Text
    role: Text
    start: Text
    end: Text | None = None
    kind: Literal["employment", "apprenticeship", "internship", "other"]
    counts_as_professional_experience: bool | None = None
    ongoing: bool | None = None
    status_as_of: Text | None = None
    evidence: list[Text] = Field(default_factory=list)

    @field_validator("start", "end")
    @classmethod
    def validate_date(cls, value: str | None) -> str | None:
        if value is not None:
            date_bounds(value)
        return value

    @model_validator(mode="after")
    def validate_order(self) -> Self:
        if self.end and date_bounds(self.start)[0] > date_bounds(self.end)[1]:
            raise ValueError("experience end must not precede start")
        if self.ongoing is None:
            if self.status_as_of is not None:
                raise ValueError("status date requires an explicit ongoing status")
            return self
        known_on = status_date(self.status_as_of)
        if not self.evidence:
            raise ValueError("an explicit ongoing status requires evidence")
        if date_bounds(self.start)[0] > known_on:
            raise ValueError("an employment status cannot precede its possible start")
        if self.ongoing and self.end is not None:
            raise ValueError("ongoing employment cannot have an end date")
        if self.end is not None and date_bounds(self.end)[0] > known_on:
            raise ValueError("ended employment cannot end after its status attestation")
        return self


class Skill(ConfigModel):
    name: Text
    evidence: list[Text] = Field(default_factory=list)


class Language(ConfigModel):
    name: Text
    proficiency: Text | None = None
    evidence: list[Text] = Field(default_factory=list)


class WorkAuthorization(ConfigModel):
    location: Text
    status: Literal["authorized", "requires_sponsorship", "unknown"] = "unknown"
    evidence: list[Text] = Field(default_factory=list)


class Project(ConfigModel):
    name: Text
    description: Text
    skills: list[Text] = Field(default_factory=list)
    evidence: list[Text] = Field(default_factory=list)


class CompensationPreferences(ConfigModel):
    currency: Annotated[str, Field(pattern=r"^[A-Z]{3}$")]
    target_annual_total: PositiveNumber | None = None
    fallback_annual_total: PositiveNumber | None = None

    @model_validator(mode="after")
    def validate_thresholds(self) -> Self:
        if self.fallback_annual_total is not None and (
            self.target_annual_total is None
            or self.fallback_annual_total > self.target_annual_total
        ):
            raise ValueError("fallback requires a target and must not exceed it")
        return self


class CareerPreferences(ConfigModel):
    availability: Text | None = None
    target_roles: Annotated[list[Text], Field(min_length=1)]
    target_seniority: list[Text] = Field(default_factory=list)
    maximum_experience_years: NonnegativeNumber | None = None
    locations: list[Text] = Field(default_factory=list)
    compensation: CompensationPreferences
    objectives: list[Text] = Field(default_factory=list)

    @field_validator("availability")
    @classmethod
    def validate_availability(cls, value: str | None) -> str | None:
        if value is not None:
            date_bounds(value)
        return value


class CandidateProfile(ConfigModel):
    schema_version: Literal[1]
    education: list[Education] | None = None
    experience: list[Experience] | None = None
    skills: list[Skill] | None = None
    languages: list[Language] | None = None
    work_authorizations: list[WorkAuthorization] | None = None
    projects: list[Project] | None = None
    preferences: CareerPreferences


def profile_hash_payload(profile: CandidateProfile) -> dict:
    """Preserve legacy hashes while additive attested facts remain unknown.

    Serialization still exposes nulls. Only this hash view omits the new null fields;
    known statuses, dates and evidence remain part of the canonical profile snapshot.
    """
    payload = profile.model_dump(mode="json")
    for section, fields in (
        ("education", ("completed", "completion_date", "status_as_of")),
        ("experience", ("ongoing", "status_as_of")),
    ):
        for item in payload[section] or []:
            for name in fields:
                if item[name] is None:
                    del item[name]
    return payload


def profile_hash(profile: CandidateProfile) -> str:
    """Bind analyses to the canonical profile snapshot, preserving legacy nulls."""
    return canonical_hash(profile_hash_payload(profile))


class Source(ConfigModel):
    key: Key
    provider: Literal[
        "greenhouse",
        "lever",
        "ashby",
        "smartrecruiters",
        "rss",
        "official_careers",
        "authorized_api",
        "web_search",
        "email",
    ]
    board_token: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]+$")] | None = None
    enabled: bool = False
    disabled_reason: Text | None = None
    official_careers_url: Text | None = None

    @field_validator("official_careers_url")
    @classmethod
    def validate_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        try:
            parsed = urlsplit(value)
            port = parsed.port
            valid = (
                parsed.scheme == "https"
                and parsed.hostname
                and not parsed.username
                and not parsed.password
                and not re.search(r"[\s\\]", value)
                and (port is None or 1 <= port <= 65535)
            )
        except ValueError:
            valid = False
        if not valid:
            raise ValueError("use an absolute HTTPS URL without credentials or whitespace")
        return value

    @model_validator(mode="after")
    def validate_activation(self) -> Self:
        if not self.enabled and not self.disabled_reason:
            raise ValueError("disabled sources require a disabled_reason")
        if self.enabled:
            if self.provider != "greenhouse":
                raise ValueError("only Greenhouse sources can be configured as enabled in Phase 1")
            if not self.board_token or not self.official_careers_url:
                raise ValueError("enabled sources require a board_token and official_careers_url")
            if self.disabled_reason:
                raise ValueError("enabled sources must not have a disabled_reason")
        return self


class Company(ConfigModel):
    key: Key
    name: Text
    category: Literal["big-tech-ai", "quantitative-finance", "banking-insurance-asset-management"]
    sources: list[Source] = Field(default_factory=list)
    disabled_reason: Text | None = None

    @model_validator(mode="after")
    def validate_sources(self) -> Self:
        if not any(source.enabled for source in self.sources) and not self.disabled_reason:
            raise ValueError("companies without enabled sources require a disabled_reason")
        if any(source.enabled for source in self.sources) and self.disabled_reason:
            raise ValueError("companies with enabled sources must not have a disabled_reason")
        return self


class CompanyWatchlist(ConfigModel):
    schema_version: Literal[1]
    companies: list[Company]

    @model_validator(mode="after")
    def validate_identity(self) -> Self:
        company_keys = [company.key for company in self.companies]
        source_keys = [source.key for company in self.companies for source in company.sources]
        if len(set(company_keys)) != len(company_keys):
            raise ValueError("company keys must be unique")
        if len(set(source_keys)) != len(source_keys):
            raise ValueError("source keys must be unique across the watchlist")
        scopes = [
            (source.provider, source.board_token)
            for company in self.companies
            for source in company.sources
            if source.enabled
        ]
        if len(set(scopes)) != len(scopes):
            raise ValueError("enabled provider/board scopes must be unique")
        return self


class CollectionLimits(ConfigModel):
    connect_timeout_seconds: PositiveNumber = 5
    read_timeout_seconds: PositiveNumber = 20
    max_attempts: Annotated[int, Field(ge=1, le=10)] = 3
    max_response_bytes: Annotated[int, Field(ge=1)] = 10 * 1024 * 1024
    max_retry_wait_seconds: NonnegativeNumber = 60
    run_deadline_seconds: PositiveNumber = 300
    min_request_interval_seconds: PositiveNumber = 1
    max_pages: Annotated[int, Field(ge=1)] = 100
    max_items: Annotated[int, Field(ge=1)] = 10000


class ReconciliationPolicy(ConfigModel):
    complete_omissions_required: Annotated[int, Field(ge=2)] = 2
    minimum_absence_hours: Annotated[float, Field(ge=24, allow_inf_nan=False)] = 24
    depletion_fraction: Annotated[float, Field(gt=0, lt=1, allow_inf_nan=False)] = 0.5


class FilterPolicy(ConfigModel):
    role_aliases: dict[Text, list[Text]] = Field(default_factory=dict)
    location_aliases: dict[Text, list[Text]] = Field(default_factory=dict)
    excluded_title_seniority: list[Text] = Field(default_factory=list)
    comparable_pay_filter_enabled: bool = False


class ExtractionLimits(ConfigModel):
    max_span_hints: Annotated[int, Field(ge=0, le=256)] = 64
    max_input_bytes: Annotated[int, Field(ge=1, le=1_048_576)] = 65_536
    max_output_bytes: Annotated[int, Field(ge=1, le=1_048_576)] = 131_072
    max_output_tokens: Annotated[int, Field(ge=1, le=32768)] = 4096
    timeout_seconds: Annotated[float, Field(gt=0, le=300, allow_inf_nan=False)] = 30


class MatchingProposalLimits(ExtractionLimits):
    """Independent bounds for local matching-response replay and its input contract."""


class InferenceBudgetPolicy(ConfigModel):
    schema_version: Literal[1]
    window_id: Annotated[str, Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=64)]
    max_calls: Annotated[int, Field(ge=0, le=1_000_000)]
    max_reserved_output_tokens: Annotated[int, Field(ge=0, le=1_000_000_000_000)]


class MatchingLocalSettings(ConfigModel):
    share_profile: bool = False
    profile_fields: Annotated[list[ProfileFieldReference], Field(max_length=128)] = Field(
        default_factory=list
    )

    @model_validator(mode="after")
    def explicit_selection(self) -> Self:
        if len(set(self.profile_fields)) != len(self.profile_fields):
            raise ValueError("shared profile fields must be unique")
        if self.share_profile and not self.profile_fields:
            raise ValueError("local profile sharing requires an explicit field selection")
        return self


class OllamaSettings(ConfigModel):
    model: Annotated[
        str,
        Field(
            min_length=1,
            max_length=200,
            pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*(?:/[A-Za-z0-9][A-Za-z0-9._-]*)*"
            r"(?::[A-Za-z0-9][A-Za-z0-9._-]*)?$",
        ),
    ]
    base_url: str = "http://127.0.0.1:11434"
    num_ctx: Annotated[int, Field(ge=512, le=131072)] = 8192
    seed: Annotated[int, Field(ge=0, le=2_147_483_647)] = 0
    max_response_bytes: Annotated[int, Field(ge=1024, le=10_485_760)] = 2_097_152

    @field_validator("model")
    @classmethod
    def local_model_only(cls, value: str) -> str:
        if value.casefold().endswith(("-cloud", ":cloud")):
            raise ValueError("use an installed local model, not a cloud model")
        return value

    @field_validator("base_url")
    @classmethod
    def loopback_endpoint(cls, value: str) -> str:
        try:
            parts = urlsplit(value)
            valid = (
                parts.scheme == "http"
                and ipaddress.ip_address(parts.hostname).is_loopback
                and parts.username is None
                and parts.password is None
                and parts.path in {"", "/"}
                and not parts.query
                and not parts.fragment
                and (parts.port is None or 1 <= parts.port <= 65535)
                and not re.search(r"[\s\\]", value)
            )
        except (ValueError, TypeError):
            valid = False
        if not valid:
            raise ValueError("use an HTTP loopback IP URL without credentials, path or query")
        return value.rstrip("/")


class Settings(ConfigModel):
    schema_version: Literal[1]
    profile_file: ConfigPath
    companies_file: ConfigPath
    database_path: ConfigPath
    collection: CollectionLimits = Field(default_factory=CollectionLimits)
    reconciliation: ReconciliationPolicy = Field(default_factory=ReconciliationPolicy)
    filters: FilterPolicy = Field(default_factory=FilterPolicy)
    extraction: ExtractionLimits = Field(default_factory=ExtractionLimits)
    matching_proposals: MatchingProposalLimits = Field(default_factory=MatchingProposalLimits)
    matching_local: MatchingLocalSettings = Field(default_factory=MatchingLocalSettings)
    ollama: OllamaSettings | None = None
    inference_budget: InferenceBudgetPolicy | None = None

    @field_validator("profile_file", "companies_file", "database_path", mode="before")
    @classmethod
    def validate_path(cls, value: object) -> object:
        if isinstance(value, str) and (not value.strip() or "\x00" in value):
            raise ValueError("file paths must not be blank or contain null characters")
        return value


@dataclass(frozen=True)
class LoadedConfiguration:
    settings: Settings
    profile: CandidateProfile
    watchlist: CompanyWatchlist


def load_configuration(path: Path | str) -> LoadedConfiguration:
    """Resolve file paths relative to settings, without creating the database."""
    try:
        settings_path = Path(path).resolve()
        settings = load_model(settings_path, Settings)
        settings = settings.model_copy(
            update={
                key: (settings_path.parent / getattr(settings, key)).resolve()
                for key in ("profile_file", "companies_file", "database_path")
            }
        )
        profile = load_model(settings.profile_file, CandidateProfile)
        watchlist = load_model(settings.companies_file, CompanyWatchlist)
    except (OSError, ValueError) as exc:
        if isinstance(exc, ConfigurationError):
            raise
        raise ConfigurationError(
            "Cannot resolve configuration paths; check the settings file"
        ) from None
    return LoadedConfiguration(settings, profile, watchlist)
