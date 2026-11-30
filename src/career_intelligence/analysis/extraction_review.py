"""Source-bound reference annotations, separate from generated interpretations."""

import json
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from career_intelligence.analysis.extraction import FactCollection, JobExtraction
from career_intelligence.config import ExtractionLimits
from career_intelligence.shared.dates import exact_date
from career_intelligence.shared.evidence import (
    SourceQuote,
    source_passage_hints,
    source_quote_matches,
)
from career_intelligence.shared.hashing import canonical_hash
from career_intelligence.shared.json import reject_constant, unique_object
from career_intelligence.shared.validation import ConfigModel, ConfigurationError, StructuredModel

MAX_REVIEW_BYTES = 1_048_576
Hash = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Text = Annotated[str, Field(min_length=1, max_length=256, pattern=r"\S")]


class ReviewSource(StructuredModel):
    title: str | None
    location: str | None
    description: str | None


class ExtractionReference(ConfigModel):
    schema_version: Literal[1] = 1
    job_id: Text
    revision: Annotated[int, Field(ge=1)]
    revision_fingerprint: Text
    source_sha256: Hash
    response_schema_sha256: Hash
    annotation_provenance: Literal["unreviewed_template", "local_declaration"] = (
        "unreviewed_template"
    )
    reviewed_by: Text | None
    reviewed_on: Text | None
    expected: JobExtraction

    @model_validator(mode="after")
    def review_declaration(self) -> Self:
        if (self.reviewed_by is None) != (self.reviewed_on is None):
            raise ValueError("reviewer and review date must both be present or absent")
        if (self.reviewed_by is None) != (self.annotation_provenance == "unreviewed_template"):
            raise ValueError("annotation provenance must agree with the review declaration")
        if self.reviewed_on is not None:
            exact_date(self.reviewed_on)
        return self


class ExtractionReviewDocument(ConfigModel):
    schema_version: Literal[1] = 1
    source: ReviewSource
    passages: Annotated[list[SourceQuote], Field(max_length=256)]
    reference: ExtractionReference


def _source(revision: dict) -> ReviewSource:
    return ReviewSource.model_validate(
        {name: revision["payload"].get(name) for name in ReviewSource.model_fields}
    )


def _binding(revision: dict, source: ReviewSource) -> dict:
    return {
        "job_id": revision["job_id"],
        "revision": revision["number"],
        "revision_fingerprint": revision["fingerprint"],
        "source_sha256": canonical_hash(source.model_dump(mode="json")),
        "response_schema_sha256": canonical_hash(JobExtraction.model_json_schema()),
    }


def extraction_review_template(
    revision: dict, limits: ExtractionLimits
) -> ExtractionReviewDocument:
    source = _source(revision)
    fields = source.model_dump(mode="json")
    hints = source_passage_hints(fields, limits.max_span_hints)
    document = ExtractionReviewDocument(
        source=source,
        passages=[
            SourceQuote(
                text=hint["text"],
                evidence={key: hint[key] for key in ("field", "start", "end")},
            )
            for hint in hints
        ],
        reference=ExtractionReference(
            **_binding(revision, source),
            reviewed_by=None,
            reviewed_on=None,
            expected=JobExtraction.model_validate(dict.fromkeys(JobExtraction.model_fields)),
        ),
    )
    # Same ASCII-safe rendering as the CLI, allowing LF/CRLF without truncation.
    if len(json.dumps(document.model_dump(mode="json")).encode("utf-8")) + 2 > MAX_REVIEW_BYTES:
        raise ConfigurationError("Extraction review exceeds the 1 MiB document limit")
    return document


def load_extraction_review(path: Path) -> ExtractionReviewDocument:
    try:
        with path.open("rb") as stream:
            payload = stream.read(MAX_REVIEW_BYTES + 1)
        if len(payload) > MAX_REVIEW_BYTES:
            raise ValueError("review exceeds size limit")
        data = json.loads(payload, object_pairs_hook=unique_object, parse_constant=reject_constant)
        return ExtractionReviewDocument.model_validate(data)
    except (OSError, ValueError, RecursionError):
        raise ConfigurationError(
            "Cannot load extraction review. Check its path, size, JSON and schema"
        ) from None


def validate_extraction_review(revision: dict, document: ExtractionReviewDocument) -> dict:
    # Revalidate nested mutable containers, including locally constructed models.
    try:
        document = ExtractionReviewDocument.model_validate(
            document.model_dump(mode="json", warnings="error")
        )
        source = _source(revision)
        binding = _binding(revision, source)
        reference = document.reference
        if source != document.source or any(
            getattr(reference, key) != value for key, value in binding.items()
        ):
            raise ValueError("review binding mismatch")
        fields = source.model_dump(mode="json")
        if not all(source_quote_matches(passage, fields) for passage in document.passages):
            raise ValueError("unsupported passage")
        for _, fact in reference.expected.fact_entries():
            if not source_quote_matches(
                SourceQuote(text=fact.text, evidence=fact.evidence), fields
            ):
                raise ValueError("unsupported reference evidence")
    except (ValueError, RecursionError):
        raise ConfigurationError(
            "Extraction review has stale bindings or unsupported source evidence"
        ) from None
    states = {}
    for name in JobExtraction.model_fields:
        value = getattr(reference.expected, name)
        states[name] = (
            "unknown"
            if value is None
            else "explicit_empty"
            if isinstance(value, FactCollection) and not value.items
            else "quoted"
        )
    return {
        "schema_version": 1,
        "scope": "source_extraction_reference_only",
        "status": "pending_review" if reference.reviewed_by is None else "declared_review",
        "annotation_provenance": reference.annotation_provenance,
        "human_review_authenticated": False,
        **binding,
        "reference_sha256": canonical_hash(reference.model_dump(mode="json")),
        "document_sha256": canonical_hash(document.model_dump(mode="json")),
        "field_states": states,
    }
