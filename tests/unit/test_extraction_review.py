"""Synthetic reference documents never establish authenticated human review."""

import json
from copy import deepcopy

import pytest

from career_intelligence.analysis.extraction import JobExtraction
from career_intelligence.analysis.extraction_review import (
    MAX_REVIEW_BYTES,
    ExtractionReviewDocument,
    extraction_review_template,
    load_extraction_review,
    validate_extraction_review,
)
from career_intelligence.config import ExtractionLimits
from career_intelligence.shared.validation import ConfigurationError


@pytest.fixture
def revision():
    return {
        "job_id": "synthetic-job",
        "number": 2,
        "fingerprint": "a" * 64,
        "payload": {
            "title": "🧪 Engineer",
            "location": None,
            "description": "🧪 Python required.\r\nNo language requirements.",
            "raw_record": {"secret": "PRIVATE_RAW"},
            "official_application_url": "https://example.invalid/PRIVATE_URL",
        },
    }


def template(revision):
    return extraction_review_template(revision, ExtractionLimits(max_span_hints=12))


def quote(text, start):
    return {
        "text": text,
        "evidence": {"field": "description", "start": start, "end": start + len(text)},
        "confidence": None,
    }


def test_template_is_bound_source_only_and_cannot_be_mistaken_for_complete_annotations(revision):
    before = deepcopy(revision)
    document = template(revision)
    report = validate_extraction_review(revision, document)
    assert report["status"] == "pending_review" and not report["human_review_authenticated"]
    assert document.reference.reviewed_by is document.reference.reviewed_on is None
    assert document.reference.expected.model_dump() == dict.fromkeys(JobExtraction.model_fields)
    assert set(report["field_states"].values()) == {"unknown"}
    assert document.source.location is None and document.source.description.startswith("🧪")
    assert "PRIVATE_" not in document.model_dump_json() and revision == before
    assert len(document.passages) <= 12
    for passage in document.passages:
        field = revision["payload"][passage.evidence.field]
        assert field[passage.evidence.start : passage.evidence.end] == passage.text
    assert template(revision) == document


def test_local_declaration_preserves_unknown_explicit_empty_and_quotes_without_authentication(
    revision,
):
    values = template(revision).model_dump(mode="json")
    reference = values["reference"]
    reference.update(
        reviewed_by="Synthetic reviewer declaration",
        reviewed_on="2026-11-30",
        annotation_provenance="local_declaration",
    )
    reference["expected"]["required_qualifications"] = {
        "items": [quote("Python required.", 2)],
        "empty_evidence": None,
    }
    reference["expected"]["language_requirements"] = {
        "items": [],
        "empty_evidence": quote("No language requirements.", 20),
    }
    document = ExtractionReviewDocument.model_validate(values)
    report = validate_extraction_review(revision, document)
    assert report["status"] == "declared_review" and not report["human_review_authenticated"]
    assert report["field_states"]["required_qualifications"] == "quoted"
    assert report["field_states"]["language_requirements"] == "explicit_empty"
    assert report["field_states"]["compensation"] == "unknown"
    assert "Synthetic reviewer" not in json.dumps(report)
    assert "overall_score" not in report and "extraction" not in report


@pytest.mark.parametrize("change", ["job", "revision", "fingerprint", "source", "schema"])
def test_all_reference_bindings_are_checked_before_accepting_review(revision, change):
    document = template(revision)
    if change == "job":
        revision["job_id"] = "other-job"
    elif change == "revision":
        revision["number"] += 1
    elif change == "fingerprint":
        revision["fingerprint"] = "b" * 64
    elif change == "source":
        revision["payload"]["description"] += "PRIVATE_CHANGED"
    else:
        document.reference.response_schema_sha256 = "b" * 64
    with pytest.raises(ConfigurationError) as error:
        validate_extraction_review(revision, document)
    assert "PRIVATE_" not in str(error.value)


@pytest.mark.parametrize("target", ["passage", "fact", "empty_fact", "source_copy"])
def test_every_quote_and_source_copy_is_checked_even_in_pending_references(revision, target):
    values = template(revision).model_dump(mode="json")
    if target == "passage":
        values["passages"][-1]["text"] = "PRIVATE_INVENTED"
    elif target == "source_copy":
        values["source"]["description"] = "PRIVATE_INVENTED"
    elif target == "fact":
        values["reference"]["expected"]["compensation"] = {
            "items": [quote("Python required.", 2), quote("PRIVATE_INVENTED", 2)],
            "empty_evidence": None,
        }
    else:
        values["reference"]["expected"]["language_requirements"] = {
            "items": [],
            "empty_evidence": quote("PRIVATE_INVENTED", 2),
        }
    with pytest.raises(ConfigurationError) as error:
        validate_extraction_review(revision, ExtractionReviewDocument.model_validate(values))
    assert "PRIVATE_" not in str(error.value)


def test_nested_mutations_are_revalidated(revision):
    document = template(revision)
    document.passages[0].evidence = {"field": "PRIVATE_FIELD", "start": 0, "end": 1}
    with pytest.raises(ConfigurationError):
        validate_extraction_review(revision, document)


@pytest.mark.parametrize(
    "metadata",
    [
        {"reviewed_by": "Synthetic"},
        {"reviewed_on": "2026-11-30"},
        {"reviewed_by": " ", "reviewed_on": "2026-11-30"},
        {"reviewed_by": "Synthetic", "reviewed_on": "2026-02-30"},
        {"reviewed_by": "Synthetic", "reviewed_on": "2026-11"},
        {"reviewed_by": "Synthetic", "reviewed_on": 2026},
        {"schema_version": True},
        {"revision": True},
        {"annotation_provenance": "local_declaration"},
        {"reviewed_by": "Synthetic", "reviewed_on": "2026-11-30"},
    ],
)
def test_partial_invalid_or_coerced_metadata_is_rejected(revision, metadata):
    values = template(revision).model_dump(mode="json")
    values["reference"].update(metadata)
    with pytest.raises(ValueError):
        ExtractionReviewDocument.model_validate(values)


@pytest.mark.parametrize(
    "payload",
    [
        b"{",
        b'{"PRIVATE_KEY": NaN}',
        b'{"schema_version":1,"schema_version":1}',
        b'{"PRIVATE_KEY":"PRIVATE_VALUE"}',
        b"\xff",
    ],
)
def test_loader_rejects_malformed_duplicates_unknown_fields_and_encoding_safely(tmp_path, payload):
    path = tmp_path / "reference.json"
    path.write_bytes(payload)
    with pytest.raises(ConfigurationError) as error:
        load_extraction_review(path)
    assert "PRIVATE_" not in str(error.value)


def test_loader_round_trip_and_size_limit(tmp_path, revision):
    path = tmp_path / "reference.json"
    document = template(revision)
    path.write_text(document.model_dump_json(), encoding="utf-8")
    assert load_extraction_review(path) == document
    path.write_bytes(b" " * (MAX_REVIEW_BYTES + 1))
    with pytest.raises(ConfigurationError):
        load_extraction_review(path)


def test_template_never_truncates_large_or_ascii_escaped_source(revision):
    revision["payload"]["description"] = "🧪" * 100_000
    with pytest.raises(ConfigurationError):
        template(revision)


def test_maximum_export_round_trips_with_windows_crlf_and_rejects_one_extra_byte(
    revision, tmp_path
):
    limits = ExtractionLimits(max_span_hints=0)
    revision["payload"]["description"] = ""
    initial = extraction_review_template(revision, limits)
    overhead = len(json.dumps(initial.model_dump(mode="json")).encode("utf-8"))
    revision["payload"]["description"] = "x" * (MAX_REVIEW_BYTES - overhead - 2)
    document = extraction_review_template(revision, limits)
    rendered = json.dumps(document.model_dump(mode="json")).encode("utf-8") + b"\r\n"
    assert len(rendered) == MAX_REVIEW_BYTES
    path = tmp_path / "maximum.json"
    path.write_bytes(rendered)
    assert (
        validate_extraction_review(revision, load_extraction_review(path))["status"]
        == "pending_review"
    )
    revision["payload"]["description"] += "x"
    with pytest.raises(ConfigurationError):
        extraction_review_template(revision, limits)


def test_annotation_is_independent_of_prompt_hint_quota_but_document_hash_is_not(revision):
    original = template(revision)
    without = extraction_review_template(revision, ExtractionLimits(max_span_hints=0))
    first = validate_extraction_review(revision, original)
    second = validate_extraction_review(revision, without)
    assert first["reference_sha256"] == second["reference_sha256"]
    assert first["document_sha256"] != second["document_sha256"]
