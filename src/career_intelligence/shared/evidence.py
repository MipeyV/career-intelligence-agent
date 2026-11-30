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


def source_passage_hints(fields: dict, limit: int) -> list[dict]:
    """Sample exact bounded passages across a description, plus two context hints.

    This is a quotation aid, not semantic selection. Keep the legacy token hints
    separate so existing matching requests retain their prompt/input contract.
    """
    if limit <= 0:
        return []
    context = []
    for field in ("title", "location"):
        text = fields.get(field)
        if isinstance(text, str):
            span = next(_passage_spans(text), None)
            if span is not None:
                start, end = span
                context.append(
                    {"field": field, "start": start, "end": end, "text": text[start:end]}
                )
    text = fields.get("description")
    if not isinstance(text, str):
        return context[:limit]
    count = sum(1 for _ in _passage_spans(text))
    if not count:
        return context[:limit]
    slots = min(count, max(1, limit - len(context)))
    # Two streaming passes avoid retaining all candidate spans for long sources.
    selected = {0} if slots == 1 else {i * (count - 1) // (slots - 1) for i in range(slots)}
    hints = [
        {"field": "description", "start": start, "end": end, "text": text[start:end]}
        for index, (start, end) in enumerate(_passage_spans(text))
        if index in selected
    ]
    return hints + context[: limit - len(hints)]


_PASSAGE_BREAKS = re.compile(r"[.!?](?=\s|$)|[\r\n]+")
_WORDS = re.compile(r"\S+")
_PASSAGE_CHARACTERS = 512


def _passage_spans(text: str):
    """Sentence/line units, split at word boundaries without rebuilding text."""
    start = 0
    for match in _PASSAGE_BREAKS.finditer(text):
        yield from _bounded_passage_spans(text, start, match.end())
        start = match.end()
    yield from _bounded_passage_spans(text, start, len(text))


def _bounded_passage_spans(text: str, start: int, end: int):
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    if start == end:
        return
    if end - start <= _PASSAGE_CHARACTERS:
        yield start, end
        return
    chunk_start = chunk_end = None
    for match in _WORDS.finditer(text, start, end):
        word_start, word_end = match.span()
        if chunk_start is not None and word_end - chunk_start > _PASSAGE_CHARACTERS:
            yield chunk_start, chunk_end
            chunk_start = chunk_end = None
        # An overlong unbroken token is omitted rather than cut into fake words.
        if word_end - word_start <= _PASSAGE_CHARACTERS:
            if chunk_start is None:
                chunk_start = word_start
            chunk_end = word_end
    if chunk_start is not None:
        yield chunk_start, chunk_end
