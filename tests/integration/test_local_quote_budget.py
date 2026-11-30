"""Synthetic mocked provider calls exercise real persistent quota accounting."""

import asyncio
import hashlib
import json
import sqlite3
from copy import deepcopy
from dataclasses import asdict

import pytest

from career_intelligence.analysis.quote_extraction import (
    build_quote_catalog,
    quote_response_template,
)
from career_intelligence.config import ExtractionLimits, InferenceBudgetPolicy, OllamaSettings
from career_intelligence.persistence.backup import copy_database
from career_intelligence.persistence.inference_budget import read_budget
from career_intelligence.persistence.sqlite import StorageError, Store
from career_intelligence.providers.contracts import (
    InvalidProviderOutputError,
    OutputLimitError,
    ProviderNotInstalledError,
    ProviderRequest,
    ProviderResponse,
)
from career_intelligence.providers.ollama import OllamaProvider
from career_intelligence.shared.hashing import canonical_hash
from career_intelligence.shared.provider_usage import ProviderUsage
from career_intelligence.workflows.budgets import PersistentBudgetGate
from career_intelligence.workflows.quote_extraction_local import extract_quote_ids_local


@pytest.fixture
def context(tmp_path):
    path = tmp_path / "quote-local.sqlite3"
    with Store(path):
        pass
    source = {
        "job_id": "synthetic",
        "number": 1,
        "fingerprint": "a" * 64,
        "payload": {
            "title": "Engineer",
            "location": None,
            "description": "Python required.",
            "raw_record": {"secret": "PRIVATE_RAW"},
        },
    }
    settings = OllamaSettings(model="synthetic-model")
    limits = ExtractionLimits(max_output_tokens=128)
    policy = InferenceBudgetPolicy(
        schema_version=1,
        window_id="synthetic-local-quotes",
        max_calls=1,
        max_reserved_output_tokens=128,
    )
    return source, settings, limits, path, policy


def run(context, **options):
    source, settings, limits, path, policy = context
    return asyncio.run(
        extract_quote_ids_local(source, settings, limits, path=path, policy=policy, **options)
    )


def wire(source, limits):
    catalog = build_quote_catalog(source, limits)
    values = quote_response_template(catalog)
    values["technical_skills"] = {
        "items": [{"quote_id": catalog.quotes[0].quote_id}],
        "empty_quote_id": None,
    }
    return json.dumps(values)


def test_reservation_precedes_provider_and_preserves_charge_and_usage_after_resolution(
    context, monkeypatch
):
    source, _, limits, path, policy = context
    text = wire(source, limits)
    usage = ProviderUsage(
        source="ollama_api_chat",
        status="complete",
        input_tokens=10,
        output_tokens=5,
        response_sha256="f" * 64,
    )
    calls = []

    async def generate(self, request):
        calls.append(request)
        current = read_budget(path, policy)
        assert current.calls_reserved == 1 and current.output_tokens_reserved == 128
        # A writer transaction can start while inference is awaiting.
        with sqlite3.connect(path) as con:
            con.execute("BEGIN IMMEDIATE")
            con.rollback()
        return ProviderResponse(text, usage)

    monkeypatch.setattr(OllamaProvider, "generate", generate)
    report = run(context)
    assert report["status"] == "complete" and report["provider_attempts"] == 1
    assert report["request_sha256"] == canonical_hash(asdict(calls[0]))
    assert report["returned_text_sha256"] == hashlib.sha256(text.encode()).hexdigest()
    assert report["budget"]["state"] == "returned" and report["budget"]["actual_output_tokens"] == 5
    assert report["budget"]["actual_cost"] is None and report["model_identity_verified"] is False
    assert report["review_required"] and report["reviewed_by"] is report["reviewed_on"] is None
    second = run(context)
    assert second["status"] == "budget_exhausted" and second["provider_attempts"] == 0
    assert len(calls) == 1 and read_budget(path, policy).output_tokens_reserved == 128
    copy_database(path, path.parent / "backup.sqlite3")
    copy_database(path.parent / "backup.sqlite3", path.parent / "restored.sqlite3")
    assert read_budget(path.parent / "restored.sqlite3", policy) == read_budget(path, policy)


@pytest.mark.parametrize(
    "mode,status,reason",
    [
        ("json", "invalid_output", "json_invalid"),
        ("id", "invalid_output", "unknown_quote_id"),
        ("catalog", "invalid_output", "catalog_mismatch"),
        ("extra", "invalid_output", "schema_invalid"),
        ("nontext", "invalid_output", "non_text"),
    ],
)
def test_returned_but_rejected_content_never_refunds_or_exposes_data(
    context, monkeypatch, mode, status, reason
):
    values = json.loads(wire(context[0], context[2]))
    if mode == "id":
        values["technical_skills"]["items"][0]["quote_id"] = "q999"
    if mode == "catalog":
        values["catalog_sha256"] = "b" * 64
    if mode == "extra":
        values["PRIVATE_KEY"] = "PRIVATE_VALUE"
    response = (
        None if mode == "nontext" else "{PRIVATE_VALUE" if mode == "json" else json.dumps(values)
    )

    async def generate(*args):
        return response

    monkeypatch.setattr(OllamaProvider, "generate", generate)
    report = run(context)
    assert (
        report["status"] == status and report["reason"] == reason and report["extraction"] is None
    )
    assert report["budget"]["state"] == "returned" and report["provider_attempts"] == 1
    assert "PRIVATE_" not in json.dumps(report)
    assert read_budget(context[3], context[4]).calls_reserved == 1


@pytest.mark.parametrize(
    "error,status,reason",
    [
        (ProviderNotInstalledError(), "provider_not_installed", None),
        (OutputLimitError(), "output_limit", None),
        (
            InvalidProviderOutputError(reason="generation_length"),
            "invalid_output",
            "generation_length",
        ),
        (InvalidProviderOutputError(reason="tool_calls"), "invalid_output", "tool_calls"),
        (TimeoutError(), "timeout", None),
        (RuntimeError("PRIVATE_PROVIDER_ERROR"), "provider_unavailable", None),
    ],
)
def test_provider_failures_stay_charged_with_safe_reasons(
    context, monkeypatch, error, status, reason
):
    async def generate(*args):
        raise error

    monkeypatch.setattr(OllamaProvider, "generate", generate)
    report = run(context)
    assert report["status"] == status and report["reason"] == reason
    assert report["budget"]["state"] == "failed" and report["provider_attempts"] == 1
    assert report["returned_text_sha256"] is None and "PRIVATE_" not in json.dumps(report)


@pytest.mark.parametrize("mode", ["input", "empty", "exhausted", "policy"])
def test_preflight_guards_never_enter_provider(context, monkeypatch, mode):
    async def forbidden(*args):
        raise AssertionError("Provider must not be entered")

    monkeypatch.setattr(OllamaProvider, "generate", forbidden)
    if mode == "input":
        context[2].max_input_bytes = 1
    elif mode == "empty":
        context[2].max_span_hints = 0
    elif mode == "exhausted":
        context[4].max_calls = 0
    else:

        async def ok(*args):
            return wire(context[0], context[2])

        monkeypatch.setattr(OllamaProvider, "generate", ok)
        assert run(context)["status"] == "complete"
        monkeypatch.setattr(OllamaProvider, "generate", forbidden)
        context[4].max_calls = 2
    before = context[3].read_bytes()
    report = run(context)
    assert (
        report["status"]
        == {
            "input": "input_limit",
            "empty": "empty_catalog",
            "exhausted": "budget_exhausted",
            "policy": "budget_unavailable",
        }[mode]
    )
    assert report["provider_attempts"] == 0
    if mode != "exhausted":
        assert context[3].read_bytes() == before
    else:
        # A first denied reservation can commit the immutable window policy.
        assert read_budget(context[3], context[4]).calls_reserved == 0


def test_cancellation_and_timeout_keep_original_identity_and_charge(context, monkeypatch):
    cancelled = asyncio.CancelledError("PRIVATE_CANCEL")

    async def cancel(*args):
        raise cancelled

    monkeypatch.setattr(OllamaProvider, "generate", cancel)
    with pytest.raises(asyncio.CancelledError) as caught:
        run(context)
    assert caught.value is cancelled
    assert read_budget(context[3], context[4]).calls_reserved == 1
    with sqlite3.connect(context[3]) as con:
        assert con.execute("SELECT status FROM inference_reservations").fetchone()[0] == "cancelled"


def test_cooperative_deadline_is_charged_as_cancelled(context, monkeypatch):
    async def slow(*args):
        await asyncio.Event().wait()

    monkeypatch.setattr(OllamaProvider, "generate", slow)
    context[2].timeout_seconds = 0.01
    report = run(context)
    assert report["status"] == "timeout" and report["budget"]["state"] == "cancelled"
    assert read_budget(context[3], context[4]).output_tokens_reserved == 128


def test_snapshots_source_settings_limits_and_full_policy_across_await(context, monkeypatch):
    source, settings, limits, _, policy = context
    text = wire(source, limits)
    original_settings = deepcopy(settings.model_dump(mode="json"))

    async def generate(self, request):
        await asyncio.sleep(0)
        source["payload"]["description"] = "PRIVATE_REPLACEMENT"
        settings.model = "changed-model"
        limits.max_output_bytes = 1
        policy.max_calls = 99
        assert self.settings.model == original_settings["model"]
        return text

    monkeypatch.setattr(OllamaProvider, "generate", generate)
    report = run(context)
    assert report["status"] == "complete" and report["limits"]["max_output_bytes"] > 1
    assert report["provider_settings"] == original_settings and "PRIVATE_" not in json.dumps(report)
    assert report["budget"]["usage"]["max_calls"] == 1


def test_storage_denial_never_enters_provider_or_exposes_error_values(context, monkeypatch):
    def fail(*args, **kwargs):
        raise StorageError("PRIVATE_STORAGE")

    async def forbidden(*args):
        raise AssertionError("No provider before durable reservation")

    monkeypatch.setattr("career_intelligence.workflows.budgets.reserve_budget", fail)
    monkeypatch.setattr(OllamaProvider, "generate", forbidden)
    report = run(context)
    assert report["status"] == "budget_unavailable" and report["provider_attempts"] == 0
    assert report["budget"]["reason"] == "storage_error" and "PRIVATE_" not in json.dumps(report)


def test_recording_failure_keeps_charge_without_retry_or_false_terminal_record(
    context, monkeypatch
):
    text = wire(context[0], context[2])
    calls = []

    async def generate(*args):
        calls.append(1)
        return text

    def fail(*args, **kwargs):
        raise StorageError("PRIVATE_STORAGE")

    monkeypatch.setattr(OllamaProvider, "generate", generate)
    monkeypatch.setattr("career_intelligence.workflows.budgets.finish_reservation", fail)
    report = run(context)
    assert report["status"] == "complete" and report["budget"]["state"] == "recording_failed"
    assert report["provider_attempts"] == 1 and len(calls) == 1
    with sqlite3.connect(context[3]) as con:
        assert con.execute("SELECT status FROM inference_reservations").fetchone()[0] == "reserved"
    assert read_budget(context[3], context[4]).calls_reserved == 1
    assert "PRIVATE_" not in json.dumps(report)


def test_quota_is_shared_with_other_existing_analysis_calls(context, monkeypatch):
    path, policy = context[3:]
    earlier = PersistentBudgetGate(path, policy, "matching")
    earlier.reserve(ProviderRequest("synthetic system", "{}", "{}", 128))
    earlier.finish("failed")

    async def forbidden(*args):
        raise AssertionError("Window already exhausted")

    monkeypatch.setattr(OllamaProvider, "generate", forbidden)
    report = run(context)
    assert report["status"] == "budget_exhausted" and report["provider_attempts"] == 0
    assert read_budget(path, policy).calls_reserved == 1
