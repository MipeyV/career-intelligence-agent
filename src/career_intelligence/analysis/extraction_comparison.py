"""Mechanical evidence differences; no accuracy score or semantic approval."""

from collections import Counter

from career_intelligence.analysis.extraction import FactCollection, JobExtraction, QuotedFact
from career_intelligence.analysis.extraction_review import (
    ExtractionReviewDocument,
    validate_extraction_review,
)
from career_intelligence.shared.evidence import SourceQuote, source_quote_matches
from career_intelligence.shared.validation import ConfigurationError

COMPARISON_VERSION = "exact-evidence-v1"


def _evidence(value):
    if isinstance(value, QuotedFact):
        facts = [value]
        state = "quoted"
    elif isinstance(value, FactCollection):
        facts = value.items if value.items else [value.empty_evidence]
        state = "quoted" if value.items else "explicit_empty"
    else:
        return "unknown", Counter()
    return state, Counter(
        (fact.text, fact.evidence.field, fact.evidence.start, fact.evidence.end) for fact in facts
    )


def compare_extraction_reference(
    revision: dict, document: ExtractionReviewDocument, candidate: JobExtraction
) -> dict:
    try:
        document = ExtractionReviewDocument.model_validate(
            document.model_dump(mode="json", warnings="error")
        )
    except (ValueError, RecursionError):
        raise ConfigurationError("Cannot compare an invalid extraction reference") from None
    reference = validate_extraction_review(revision, document)
    try:
        candidate = JobExtraction.model_validate(
            candidate.model_dump(mode="json", warnings="error")
        )
        fields = document.source.model_dump(mode="json")
        for _, fact in candidate.fact_entries():
            if not source_quote_matches(
                SourceQuote(text=fact.text, evidence=fact.evidence), fields
            ):
                raise ValueError("unsupported response evidence")
    except (ValueError, RecursionError):
        raise ConfigurationError("Cannot compare unsupported extraction evidence") from None
    # Even pending and unknown dimensions must not hide unsupported candidate facts.
    if reference["status"] != "declared_review":
        return {"status": "pending_review", "fields": None}
    comparisons = {}
    for name in JobExtraction.model_fields:
        expected = _evidence(getattr(document.reference.expected, name))
        response = _evidence(getattr(candidate, name))
        comparison = (
            "reference_unknown"
            if expected[0] == "unknown"
            else "response_unknown"
            if response[0] == "unknown"
            else "same_evidence"
            if expected == response
            else "different_evidence"
        )
        comparisons[name] = {
            "reference_state": expected[0],
            "response_state": response[0],
            "comparison": comparison,
        }
    return {"status": "compared", "fields": comparisons}
