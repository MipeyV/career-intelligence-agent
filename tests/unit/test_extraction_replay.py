"""Assistant-authored synthetic contracts, not independently reviewed model labels."""

import asyncio
import hashlib
import json
from copy import deepcopy

import pytest

from career_intelligence.analysis.extraction import JobExtraction
from career_intelligence.analysis.extraction_comparison import compare_extraction_reference
from career_intelligence.analysis.extraction_review import extraction_review_template
from career_intelligence.config import ExtractionLimits
from career_intelligence.providers.contracts import ProviderRequest
from career_intelligence.providers.fixture import FixtureProvider, SnapshotFixtureProvider
from career_intelligence.shared.hashing import canonical_hash
from career_intelligence.shared.validation import ConfigurationError
from career_intelligence.workflows.extraction_replay import replay_extraction_reference

SOURCE = "🧪 Python required. Java required. Rust preferred. No language requirements."


def quote(text):
    start = SOURCE.index(text)
    return {
        "text": text,
        "evidence": {"field": "description", "start": start, "end": start + len(text)},
        "confidence": None,
    }


def collection(*texts):
    return {"items": [quote(text) for text in texts], "empty_evidence": None}


@pytest.fixture
def context():
    revision = {
        "job_id": "synthetic",
        "number": 1,
        "fingerprint": "a" * 64,
        "payload": {"title": "Engineer", "location": None, "description": SOURCE},
    }
    limits = ExtractionLimits()
    document = extraction_review_template(revision, limits)
    values = dict.fromkeys(JobExtraction.model_fields)
    values["required_qualifications"] = collection("Python required.", "Java required.")
    values["language_requirements"] = {
        "items": [],
        "empty_evidence": quote("No language requirements."),
    }
    document.reference.expected = JobExtraction.model_validate(values)
    document.reference.annotation_provenance = "local_declaration"
    document.reference.reviewed_by = "Synthetic unverified declaration"
    document.reference.reviewed_on = "2026-11-30"
    return revision, document, values, limits


def compare(context, values=None):
    revision, document, original, _ = context
    return compare_extraction_reference(
        revision, document, JobExtraction.model_validate(values or original)
    )


def replay(context, path, *, limits=None):
    revision, document, _, original = context
    return asyncio.run(
        replay_extraction_reference(revision, document, path, limits=limits or original)
    )


def test_comparison_ignores_confidence_and_collection_order_but_not_unknowns(context):
    values = deepcopy(context[2])
    values["required_qualifications"]["items"].reverse()
    values["required_qualifications"]["items"][0]["confidence"] = 0.99
    values["technical_skills"] = collection("Python")
    report = compare(context, values)
    assert report["status"] == "compared"
    assert report["fields"]["required_qualifications"]["comparison"] == "same_evidence"
    assert report["fields"]["language_requirements"]["comparison"] == "same_evidence"
    assert report["fields"]["technical_skills"]["comparison"] == "reference_unknown"
    assert report["fields"]["compensation"]["comparison"] == "reference_unknown"
    assert "score" not in json.dumps(report) and "Python" not in json.dumps(report)


@pytest.mark.parametrize("change", ["unknown", "alternative", "duplicate", "empty_as_quote"])
def test_mechanical_differences_do_not_declare_semantic_errors(context, change):
    values = deepcopy(context[2])
    target = "required_qualifications"
    if change == "unknown":
        values[target] = None
    elif change == "alternative":
        values[target] = collection("Python", "Java required.")
    elif change == "duplicate":
        values[target]["items"].append(quote("Python required."))
    else:
        target = "language_requirements"
        values[target] = collection("No language requirements.")
    report = compare(context, values)
    assert report["fields"][target]["comparison"] == (
        "response_unknown" if change == "unknown" else "different_evidence"
    )


def test_same_text_at_a_different_valid_position_is_a_different_reference(context):
    revision, document, values, _ = context
    revision["payload"]["description"] += " Python required."
    fresh = extraction_review_template(revision, context[3])
    fresh.reference = document.reference.model_copy(
        update={
            "source_sha256": fresh.reference.source_sha256,
        }
    )
    values = deepcopy(values)
    item = values["required_qualifications"]["items"][0]
    item["evidence"]["start"] = revision["payload"]["description"].rindex(item["text"])
    item["evidence"]["end"] = item["evidence"]["start"] + len(item["text"])
    report = compare_extraction_reference(revision, fresh, JobExtraction.model_validate(values))
    assert report["fields"]["required_qualifications"]["comparison"] == "different_evidence"


@pytest.mark.parametrize("pending", [False, True])
def test_uncompared_fields_cannot_hide_unsupported_candidate_evidence(context, pending):
    document = context[1]
    if pending:
        document.reference.reviewed_by = document.reference.reviewed_on = None
        document.reference.annotation_provenance = "unreviewed_template"
    values = deepcopy(context[2])
    values["compensation"] = collection("Python")
    values["compensation"]["items"][0]["text"] = "PRIVATE_INVENTED"
    with pytest.raises(ConfigurationError) as error:
        compare(context, values)
    assert "PRIVATE_" not in str(error.value)


def test_pending_reference_has_no_comparison_even_when_quotes_match(context):
    document = context[1]
    document.reference.reviewed_by = document.reference.reviewed_on = None
    document.reference.annotation_provenance = "unreviewed_template"
    assert compare(context) == {"status": "pending_review", "fields": None}


def test_replay_binds_exact_bytes_request_limits_and_reference_without_raw_content(
    context, tmp_path
):
    path = tmp_path / "native.json"
    payload = (json.dumps(context[2]) + "\n").encode()
    path.write_bytes(payload)
    report = replay(context, path)
    assert report["model_calls"] == 0 and report["historical_generation_verified"] is False
    assert report["fixture"] == {
        "origin": "user_selected_file",
        "read_attempts": 1,
        "bytes_read": len(payload),
        "complete_bytes": True,
        "response_sha256": hashlib.sha256(payload).hexdigest(),
    }
    assert report["validation"]["status"] == "complete"
    assert report["validation"]["prompt_version"] == "job-extraction-v3"
    assert len(report["validation"]["request_sha256"]) == 64
    assert report["reference"]["human_review_authenticated"] is False
    assert (
        report["comparison"]["fields"]["required_qualifications"]["comparison"] == "same_evidence"
    )
    assert "Synthetic unverified" not in json.dumps(report) and "Python" not in json.dumps(report)


@pytest.mark.parametrize(
    "payload,reason",
    [
        (b"{PRIVATE_VALUE", "json_invalid"),
        (b"{}", "schema_invalid"),
        (b"\xff", "encoding_invalid"),
        (b'{"compensation":null,"compensation":null}', "json_invalid"),
        (b'{"PRIVATE_KEY":NaN}', "json_invalid"),
    ],
)
def test_invalid_native_fixture_rejects_all_output_and_never_compares(
    context, tmp_path, payload, reason
):
    path = tmp_path / "native.json"
    path.write_bytes(payload)
    report = replay(context, path)
    assert report["validation"]["status"] == "invalid_output"
    assert report["validation"]["diagnostic"]["reason"] == reason
    assert report["comparison"] == {"status": "not_compared", "fields": None}
    assert "PRIVATE_" not in json.dumps(report)


def test_unsupported_evidence_rejects_even_uncompared_response_fields(context, tmp_path):
    values = deepcopy(context[2])
    values["compensation"] = collection("Python")
    values["compensation"]["items"][0]["text"] = "PRIVATE_INVENTED"
    path = tmp_path / "bad-evidence.json"
    path.write_text(json.dumps(values), encoding="utf-8")
    report = replay(context, path)
    assert report["validation"]["status"] == "ungrounded_evidence"
    assert report["validation"]["diagnostic"]["field"] == "compensation"
    assert report["comparison"]["fields"] is None and "PRIVATE_" not in json.dumps(report)


def test_oversized_fixture_never_claims_a_full_response_digest(context, tmp_path):
    path = tmp_path / "oversized.json"
    path.write_bytes(b"PRIVATE_DATA" * 20)
    report = replay(context, path, limits=ExtractionLimits(max_output_bytes=8))
    assert report["validation"]["status"] == "output_limit"
    assert report["fixture"]["bytes_read"] == 9 and report["fixture"]["complete_bytes"] is False
    assert report["fixture"]["response_sha256"] is None and report["comparison"]["fields"] is None


def test_input_rejection_precedes_fixture_read(context, tmp_path):
    report = replay(context, tmp_path / "DO_NOT_READ", limits=ExtractionLimits(max_input_bytes=1))
    assert report["validation"]["status"] == "input_limit"
    assert report["fixture"]["read_attempts"] == report["validation"]["fixture_invocations"] == 0
    assert report["fixture"]["complete_bytes"] is report["validation"]["request_sha256"] is None


def test_unavailable_fixture_has_no_digest_or_unsafe_error(context, tmp_path):
    report = replay(context, tmp_path / "PRIVATE_PATH")
    assert report["validation"]["status"] == "provider_unavailable"
    assert report["fixture"]["read_attempts"] == 1 and report["fixture"]["bytes_read"] is None
    assert report["fixture"]["response_sha256"] is None and "PRIVATE_" not in json.dumps(report)


@pytest.mark.parametrize("damage", ["binding", "passage", "pending_fact"])
def test_reference_validation_precedes_fixture_access(context, tmp_path, monkeypatch, damage):
    async def forbidden(*args):
        raise AssertionError("No fixture access before reference validation")

    monkeypatch.setattr(SnapshotFixtureProvider, "generate", forbidden)
    if damage == "binding":
        context[1].reference.source_sha256 = "b" * 64
    elif damage == "passage":
        context[1].passages[-1].text = "PRIVATE_INVENTED"
    else:
        context[1].reference.reviewed_by = context[1].reference.reviewed_on = None
        context[1].reference.annotation_provenance = "unreviewed_template"
        values = deepcopy(context[2])
        values["compensation"] = collection("Python")
        values["compensation"]["items"][0]["text"] = "PRIVATE_INVENTED"
        context[1].reference.expected = JobExtraction.model_validate(values)
    with pytest.raises(ConfigurationError):
        replay(context, tmp_path / "DO_NOT_READ")


@pytest.mark.parametrize("change", ["system", "output_tokens", "hints"])
def test_full_request_digest_changes_with_prompt_and_request_options(
    context, tmp_path, monkeypatch, change
):
    from career_intelligence.analysis import extraction

    path = tmp_path / "native.json"
    path.write_text(json.dumps(context[2]), encoding="utf-8")
    first = replay(context, path)
    limits = context[3]
    if change == "system":
        monkeypatch.setattr(extraction, "SYSTEM_PROMPT", "Synthetic changed system prompt")
    elif change == "output_tokens":
        limits = limits.model_copy(update={"max_output_tokens": 128})
    else:
        limits = limits.model_copy(update={"max_span_hints": 0})
    second = replay(context, path, limits=limits)
    assert first["fixture"]["response_sha256"] == second["fixture"]["response_sha256"]
    assert first["validation"]["request_sha256"] != second["validation"]["request_sha256"]
    assert first["reference"]["reference_sha256"] == second["reference"]["reference_sha256"]
    if change != "hints":
        assert first["validation"]["input_sha256"] == second["validation"]["input_sha256"]


def test_inputs_and_fixture_digest_remain_snapshotted_across_await(context, tmp_path, monkeypatch):
    revision, document, values, limits = context
    original_reference = canonical_hash(document.reference.model_dump(mode="json"))
    path = tmp_path / "native.json"
    payload = json.dumps(values).encode()
    path.write_bytes(payload)
    original = SnapshotFixtureProvider.generate

    async def mutate(self, request):
        await asyncio.sleep(0)
        revision["payload"]["description"] = "PRIVATE_CHANGED"
        document.reference.expected = JobExtraction.model_validate(
            dict.fromkeys(JobExtraction.model_fields)
        )
        document.passages.clear()
        limits.max_output_bytes = 1
        result = await original(self, request)
        path.write_bytes(b"PRIVATE_REPLACEMENT")
        return result

    monkeypatch.setattr(SnapshotFixtureProvider, "generate", mutate)
    report = replay(context, path)
    assert report["validation"]["status"] == "complete"
    assert report["fixture"]["response_sha256"] == hashlib.sha256(payload).hexdigest()
    assert report["reference"]["reference_sha256"] == original_reference
    assert report["validation"]["limits"]["max_output_bytes"] > 1
    assert (
        report["comparison"]["fields"]["required_qualifications"]["comparison"] == "same_evidence"
    )


def test_snapshot_adapter_is_single_use_while_legacy_fixture_still_rereads(tmp_path):
    path = tmp_path / "response.txt"
    path.write_bytes(b"first")
    request = ProviderRequest("system", "input", "{}", 10)
    snapshot = SnapshotFixtureProvider(path, 100)
    legacy = FixtureProvider(path, 100)
    assert asyncio.run(snapshot.generate(request)) == "first"
    path.write_bytes(b"second")
    with pytest.raises(RuntimeError):
        asyncio.run(snapshot.generate(request))
    assert snapshot.payload == b"first" and snapshot.read_attempts == 1
    assert asyncio.run(legacy.generate(request)) == "second"


@pytest.mark.parametrize("limit", [0, -2, True, 1_048_577])
def test_snapshot_adapter_rejects_unbounded_byte_limits(limit, tmp_path):
    with pytest.raises(ValueError):
        SnapshotFixtureProvider(tmp_path / "DO_NOT_READ", limit)
