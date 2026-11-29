"""Exact source quotations shared by reviewed and proposed analyses."""

import re
from typing import Annotated, Literal, Self

from pydantic import ConfigDict, Field, model_validator

from career_intelligence.shared.validation import ConfigModel, StructuredModel

SourceField = Literal["title", "location", "description"]


class Evidence(StructuredModel):
    field: SourceField
    start: Annotated[int, Field(ge=0)]
    end: Annotated[int, Field(gt=0)]

    @model_validator(mode="after")
    def ordered_span(self) -> Self:
        if self.end <= self.start:
            raise ValueError("evidence end must follow start")
        return self


class SourceQuote(ConfigModel):
    model_config = ConfigDict(str_strip_whitespace=False)
    text: Annotated[str, Field(min_length=1, max_length=4096, pattern=r"\S")]
    evidence: Evidence


def source_quote_matches(quote: SourceQuote, fields: dict) -> bool:
    """Check textual presence only; this does not validate an interpretation."""
    value = fields.get(quote.evidence.field)
    return (
        isinstance(value, str)
        and quote.evidence.end <= len(value)
        and value[quote.evidence.start : quote.evidence.end] == quote.text
    )


def source_span_hints(fields: dict, limit: int) -> list[dict]:
    """Bounded position hints; the original fields remain the evidence authority."""
    hints = []
    if limit == 0:
        return hints
    for field, text in fields.items():
        if not isinstance(text, str) or not text.strip():
            continue
        spans = set()
        if len(text) <= 4096:
            spans.add((0, len(text)))
            hints.append({"field": field, "start": 0, "end": len(text), "text": text})
            if len(hints) == limit:
                return hints
        for match in re.finditer(r"\S+", text):
            start, end = match.span()
            if (start, end) in spans or end - start > 4096:
                continue
            spans.add((start, end))
            hints.append({"field": field, "start": start, "end": end, "text": text[start:end]})
            if len(hints) == limit:
                return hints
    return hints
