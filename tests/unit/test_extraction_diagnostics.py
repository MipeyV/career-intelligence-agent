"""Fixed failure codes never expose untrusted text, keys or provider exception details."""

import asyncio
import json

import pytest

from career_intelligence.analysis.extraction import (
    ExtractionDiagnostic,
    JobExtraction,
    extract_revision,
)
from career_intelligence.config import ExtractionLimits
from career_intelligence.providers.contracts import InvalidProviderOutputError


class Provider:
    def __init__(self, response):
        self.response = response

    async def generate(self, request):
        if isinstance(self.response, BaseException):
            raise self.response
        return self.response


def run(response):
    return asyncio.run(
        extract_revision(
            {
                "job_id": "synthetic",
                "number": 1,
                "fingerprint": "a" * 64,
                "payload": {"title": "Engineer", "description": "Python required."},
            },
            Provider(response),
            provider_name="synthetic",
            limits=ExtractionLimits(),
        )
    )


@pytest.mark.parametrize(
    "response,reason",
    [
        ('{"PRIVATE_VALUE":', "json_invalid"),
        ('{"compensation":null,"compensation":null}', "json_invalid"),
        ('{"PRIVATE_KEY":NaN}', "json_invalid"),
        ("{}", "schema_invalid"),
        ('{"PRIVATE_UNKNOWN_FIELD":"PRIVATE_VALUE"}', "schema_invalid"),
        ("null", "schema_invalid"),
        (None, "non_text"),
        ([], "non_text"),
        ("\ud800", "encoding_invalid"),
        (UnicodeError("PRIVATE_PROVIDER_VALUE"), "encoding_invalid"),
    ],
)
def test_invalid_output_distinguishes_boundaries_without_content(response, reason):
    result = run(response)
    assert result.schema_version == 2 and result.status == "invalid_output"
    assert result.diagnostic.reason == reason and result.diagnostic.field is None
    assert result.extraction is None and "PRIVATE_" not in result.model_dump_json()


@pytest.mark.parametrize("field", list(JobExtraction.model_fields))
def test_evidence_failure_reports_only_a_known_top_level_field(field):
    values = dict.fromkeys(JobExtraction.model_fields)
    quote = {
        "text": "PRIVATE_INVENTED",
        "evidence": {"field": "description", "start": 0, "end": 8},
        "confidence": None,
    }
    # JSON schema distinguishes collections from scalar facts without hard-coded field lists.
    schema = JobExtraction.model_json_schema()["properties"][field]
    collection = any(item.get("$ref", "").endswith("/FactCollection") for item in schema["anyOf"])
    values[field] = {"items": [quote], "empty_evidence": None} if collection else quote
    result = run(json.dumps(values))
    assert result.status == "ungrounded_evidence" and result.extraction is None
    assert result.diagnostic.reason == "evidence_mismatch" and result.diagnostic.field == field
    assert "PRIVATE_" not in result.model_dump_json()


def test_explicit_empty_evidence_remains_validated_and_grounds_no_partial_output():
    values = dict.fromkeys(JobExtraction.model_fields)
    values["required_qualifications"] = {
        "items": [],
        "empty_evidence": {
            "text": "None",
            "evidence": {"field": "description", "start": 0, "end": 4},
            "confidence": None,
        },
    }
    result = run(json.dumps(values))
    assert result.status == "ungrounded_evidence"
    assert result.diagnostic.field == "required_qualifications" and result.extraction is None


@pytest.mark.parametrize("reason", ["PRIVATE_SECRET", {"PRIVATE_KEY": "PRIVATE_VALUE"}, None, 123])
def test_untrusted_exception_reason_cannot_escape_fixed_codes(reason):
    error = InvalidProviderOutputError()
    error.reason = reason
    result = run(error)
    assert result.diagnostic.reason == "provider_invalid"
    assert "PRIVATE_" not in result.model_dump_json()


def test_unknown_provider_detail_is_not_stringified():
    class HostileError(RuntimeError):
        def __str__(self):
            raise AssertionError("Provider exceptions must not be rendered")

    result = run(HostileError())
    assert result.status == "provider_unavailable" and result.diagnostic is None


def test_success_keeps_unknown_facts_null_and_no_failure_diagnostic():
    result = run(json.dumps(dict.fromkeys(JobExtraction.model_fields)))
    assert result.status == "complete" and result.diagnostic is None
    assert result.extraction.compensation is None


def test_diagnostic_rejects_arbitrary_field_names():
    with pytest.raises(ValueError):
        ExtractionDiagnostic(reason="schema_invalid", field="PRIVATE_KEY")
