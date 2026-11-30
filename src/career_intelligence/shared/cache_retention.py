"""Explicit bounded retention of separately selected derived responses."""

import re
from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import Field, field_validator

from career_intelligence.shared.analysis_cache import Digest
from career_intelligence.shared.validation import StructuredModel

MAX_CACHE_BATCH = 1000
BatchCount = Annotated[int, Field(ge=0, le=MAX_CACHE_BATCH)]


def retention_instant(value: str) -> datetime:
    if not isinstance(value, str) or not re.fullmatch(
        r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})", value
    ):
        raise ValueError("An exact timestamp with timezone is required")
    if not value.endswith("Z") and (
        int(value[-5:-3]) > 23 or int(value[-2:]) > 59 or value.endswith("-00:00")
    ):
        raise ValueError("A valid known timezone offset is required")
    try:
        return datetime.fromisoformat(value).astimezone(UTC)
    except OverflowError:
        raise ValueError("Timestamp falls outside the supported calendar") from None


class CachePruneRequest(StructuredModel):
    before: Annotated[str, Field(max_length=40)]
    batch_size: Annotated[int, Field(ge=1, le=MAX_CACHE_BATCH)] = 100
    after_key: Digest | None = None
    apply: bool = False

    @field_validator("before")
    @classmethod
    def validate_before(cls, value):
        return retention_instant(value).isoformat()


class CachePruneReport(StructuredModel):
    schema_version: Literal[1] = 1
    mode: Literal["dry_run", "applied"]
    before: str
    batch_size: Annotated[int, Field(ge=1, le=MAX_CACHE_BATCH)]
    after_key: Digest | None
    scanned: BatchCount
    eligible: BatchCount
    deleted: BatchCount
    has_more: bool
    next_cursor: Digest | None


class MatchingCachePruneReport(CachePruneReport):
    cache_kind: Literal["matching_proposals"] = "matching_proposals"
