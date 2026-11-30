import asyncio
import hashlib
import json
import sqlite3

import pytest
from pydantic import ValidationError
from sqlalchemy import event
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from career_intelligence.analysis.extraction import JobExtraction
from career_intelligence.analysis.matching.proposals import propose_matching_local
from career_intelligence.analysis.matching.service import DIMENSIONS, load_policy
from career_intelligence.cli import main
from career_intelligence.config import (
    ExtractionLimits,
    InferenceBudgetPolicy,
    MatchingLocalSettings,
    MatchingProposalLimits,
    OllamaSettings,
    load_configuration,
)
from career_intelligence.persistence.backup import copy_database
from career_intelligence.persistence.inference_budget import finish_reservation, read_budget
from career_intelligence.persistence.sqlite import (
    USAGE_COLUMNS,
    StorageError,
    Store,
    get_revision,
    list_jobs,
)
from career_intelligence.providers.budgeted import BudgetedProvider
from career_intelligence.providers.contracts import ProviderRequest, ProviderResponse
from career_intelligence.providers.ollama import OllamaProvider
from career_intelligence.providers.usage import ollama_usage
from career_intelligence.shared.provider_usage import MAX_REPORTED_TOKENS, ProviderUsage
from career_intelligence.workflows.budgets import PersistentBudgetGate
from career_intelligence.workflows.extraction import extract_with_cache


@pytest.fixture
def ledger(tmp_path):
    path = tmp_path / "usage.sqlite3"
    with Store(path):
        pass
    policy = InferenceBudgetPolicy(
        schema_version=1,
        window_id="synthetic-usage",
        max_calls=100,
        max_reserved_output_tokens=10000,
    )
    return path, policy


def observation(**counts):
    return ollama_usage(json.dumps({"done": True, **counts}).encode())


def record(ledger, usage=None, *, outcome="returned"):
    path, policy = ledger
    gate = PersistentBudgetGate(path, policy, "extraction")
    gate.reserve(ProviderRequest("public", "synthetic", "{}", 64))
    gate.finish(outcome, usage)
    return gate


@pytest.mark.parametrize(
    "counts,status,inputs,outputs",
    [
        ({}, "missing", None, None),
        ({"prompt_eval_count": 0, "eval_count": 0}, "complete", 0, 0),
        ({"prompt_eval_count": 10, "eval_count": 5}, "complete", 10, 5),
        ({"prompt_eval_count": 10}, "partial", 10, None),
        ({"eval_count": 5}, "partial", None, 5),
        ({"prompt_eval_count": None, "eval_count": 0}, "partial", None, 0),
    ],
)
def test_provider_counts_preserve_partial_unknowns_and_explicit_zero(
    counts, status, inputs, outputs
):
    usage = observation(**counts)
    assert (usage.status, usage.input_tokens, usage.output_tokens) == (status, inputs, outputs)
    assert usage.source == "ollama_api_chat"


@pytest.mark.parametrize(
    "value", [True, False, "10", 1.5, 0.0, -1, MAX_REPORTED_TOKENS + 1, [], {}]
)
def test_malformed_counter_rejects_the_entire_observation(value):
    result = observation(prompt_eval_count=value, eval_count=5)
    assert result.status == "invalid" and result.input_tokens is result.output_tokens is None


@pytest.mark.parametrize(
    "payload",
    [
        b'{"done":false,"eval_count":5}',
        b'{"done":1,"eval_count":5}',
        b'{"eval_count":5}',
        b'{"done":true,"eval_count":1,"eval_count":2}',
        b'{"done":true,"eval_count":NaN}',
        b"not JSON",
        b"\xff",
        b"[]",
    ],
)
def test_incomplete_or_ambiguous_http_envelopes_have_no_trusted_counts(payload):
    usage = ollama_usage(payload)
    assert usage.status == "invalid"
    assert usage.response_sha256 == hashlib.sha256(payload).hexdigest()
    assert usage.input_tokens is usage.output_tokens is None


def test_text_and_prepared_model_statistics_are_not_usage_evidence():
    payload = json.dumps(
        {"done": True, "message": {"content": '{"prompt_eval_count":123,"eval_count":45}'}}
    ).encode()
    usage = ollama_usage(payload)
    assert usage.status == "missing" and usage.input_tokens is usage.output_tokens is None


def test_aggregates_expose_known_subtotals_without_zero_filling_missing_attempts(ledger):
    path, policy = ledger
    first = record(ledger, observation(prompt_eval_count=10, eval_count=0))
    assert first.report.actual_input_tokens == 10 and first.report.actual_output_tokens == 0
    assert first.report.actual_cost is None and first.report.provider_usage.status == "complete"
    usage = read_budget(path, policy)
    assert usage.provider_reported_input_tokens == 10 and usage.provider_reported_output_tokens == 0
    record(ledger, observation(prompt_eval_count=5))
    usage = read_budget(path, policy)
    assert (
        usage.provider_reported_input_tokens == 15 and usage.provider_reported_output_tokens is None
    )
    assert usage.known_output_tokens_subtotal == 0 and usage.output_known_reservations == 1
    record(ledger)
    usage = read_budget(path, policy)
    assert usage.provider_reported_input_tokens is usage.provider_reported_output_tokens is None
    assert usage.known_input_tokens_subtotal == 15 and usage.calls_reserved == 3
    assert usage.observed_usage_reservations == 2 and usage.output_tokens_reserved == 192


def test_invalid_and_missing_observations_are_distinct_from_no_observation(ledger):
    path, policy = ledger
    record(ledger, observation(prompt_eval_count=True))
    record(ledger, observation())
    record(ledger)
    usage = read_budget(path, policy)
    assert usage.calls_reserved == 3 and usage.observed_usage_reservations == 2
    assert usage.invalid_usage_reservations == 1
    assert usage.known_input_tokens_subtotal is usage.known_output_tokens_subtotal is None


def test_reported_overrun_never_increases_or_refunds_reserved_quota(ledger):
    path, policy = ledger
    gate = record(ledger, observation(prompt_eval_count=10, eval_count=65))
    assert gate.report.output_cap_exceeded is True
    usage = read_budget(path, policy)
    assert usage.output_cap_exceeded_reservations == 1
    assert usage.provider_reported_output_tokens == 65 and usage.output_tokens_reserved == 64


def test_recorded_usage_is_immutable_and_replay_cannot_count_it_twice(ledger):
    path, policy = ledger
    usage = observation(prompt_eval_count=10, eval_count=5)
    gate = record(ledger, usage)
    before = read_budget(path, policy)
    finish_reservation(path, policy.window_id, gate.report.reservation_id, "returned", usage=usage)
    assert read_budget(path, policy) == before
    with pytest.raises(StorageError, match="immutable"):
        finish_reservation(
            path,
            policy.window_id,
            gate.report.reservation_id,
            "returned",
            usage=observation(prompt_eval_count=9, eval_count=5),
        )
    assert read_budget(path, policy) == before


def test_provider_response_is_compatible_with_plain_text_and_keeps_metadata_separate(ledger):
    path, policy = ledger
    usage = observation(prompt_eval_count=10, eval_count=5)

    class Provider:
        async def generate(self, request):
            return ProviderResponse("public synthetic text", usage)

    gate = PersistentBudgetGate(path, policy, "extraction")
    result = asyncio.run(
        BudgetedProvider(Provider(), gate).generate(ProviderRequest("x", "y", "{}", 64))
    )
    assert result.text == "public synthetic text" and gate.report.actual_input_tokens == 10


def test_failed_completion_preserves_in_memory_observation_but_not_persisted_totals(ledger):
    path, policy = ledger
    gate = PersistentBudgetGate(path, policy, "extraction")
    gate.reserve(ProviderRequest("public", "synthetic", "{}", 64))

    def fail(connection, cursor, statement, parameters, context, executemany):
        if statement.startswith("UPDATE inference_reservations"):
            raise SQLAlchemyError("PRIVATE_STORAGE")

    event.listen(Engine, "before_cursor_execute", fail)
    try:
        gate.finish("returned", observation(prompt_eval_count=10, eval_count=5))
    finally:
        event.remove(Engine, "before_cursor_execute", fail)
    assert gate.report.state == "recording_failed" and gate.report.actual_input_tokens == 10
    usage = read_budget(path, policy)
    assert usage.calls_reserved == 1 and usage.observed_usage_reservations == 0
    assert usage.provider_reported_input_tokens is None


@pytest.mark.parametrize(
    "damage", ["negative", "noninteger", "source", "schema", "digest", "shape", "unfinished"]
)
def test_corrupt_usage_cannot_create_false_aggregate_totals(damage, ledger):
    path, policy = ledger
    record(ledger, observation(prompt_eval_count=10, eval_count=5))
    statement = {
        "negative": "usage_input_tokens=-1",
        "noninteger": "usage_input_tokens=1.5",
        "source": "usage_source='PRIVATE_BAD_SOURCE'",
        "schema": "usage_schema_version=2",
        "digest": "usage_response_sha256='private'",
        "shape": "usage_status='partial'",
        "unfinished": "status='reserved'",
    }[damage]
    with sqlite3.connect(path) as connection:
        connection.execute("UPDATE inference_reservations SET " + statement)
    with pytest.raises(StorageError, match="integrity"):
        read_budget(path, policy)


@pytest.mark.parametrize("rollback", [False, True])
def test_schema_five_usage_stays_unknown_and_migration_preserves_all_charges(rollback, ledger):
    path, policy = ledger
    record(ledger)
    with sqlite3.connect(path) as connection:
        for name, _ in USAGE_COLUMNS:
            connection.execute("ALTER TABLE inference_reservations DROP COLUMN " + name)
        connection.execute("DROP TABLE matching_proposal_cache")
        connection.execute("UPDATE schema_version SET version=5")
    before = path.read_bytes()
    usage = read_budget(path, policy)
    assert usage.calls_reserved == 1 and usage.provider_reported_input_tokens is None
    assert path.read_bytes() == before

    def fail(connection, cursor, statement, parameters, context, executemany):
        if "ADD COLUMN usage_output_tokens" in statement:
            raise SQLAlchemyError("PRIVATE_MIGRATION")

    if rollback:
        event.listen(Engine, "before_cursor_execute", fail)
    try:
        if rollback:
            with pytest.raises(SQLAlchemyError):
                with Store(path, recover_collection=False):
                    pass
        else:
            with Store(path, recover_collection=False):
                pass
    finally:
        if rollback:
            event.remove(Engine, "before_cursor_execute", fail)
    assert read_budget(path, policy).calls_reserved == 1
    with sqlite3.connect(path) as connection:
        assert connection.execute("SELECT version FROM schema_version").fetchone() == (
            (5,) if rollback else (7,)
        )


def test_backup_restore_preserves_provider_observations(ledger, tmp_path):
    path, policy = ledger
    record(ledger, observation(prompt_eval_count=10, eval_count=5))
    backup, restored = tmp_path / "backup.sqlite3", tmp_path / "restored.sqlite3"
    copy_database(path, backup)
    copy_database(backup, restored)
    assert read_budget(restored, policy) == read_budget(path, policy)
    with sqlite3.connect(path) as original, sqlite3.connect(restored) as recovered:
        assert (
            original.execute("SELECT * FROM inference_reservations").fetchall()
            == recovered.execute("SELECT * FROM inference_reservations").fetchall()
        )


def test_usage_model_rejects_inconsistent_knownness_and_noninteger_counts():
    for update in ({"status": "partial"}, {"input_tokens": True}, {"output_tokens": -1}):
        with pytest.raises(ValidationError):
            ProviderUsage.model_validate(
                {
                    "status": "complete",
                    "input_tokens": 10,
                    "output_tokens": 5,
                    "response_sha256": "a" * 64,
                    **update,
                }
            )


def test_cache_hits_do_not_replay_historical_usage_into_the_ledger(
    config_files, repository_root, capsys, monkeypatch
):
    settings, documents, write = config_files
    assert (
        main(
            [
                "collect",
                "--config",
                str(settings),
                "--fixture",
                str(repository_root / "tests/fixtures/greenhouse/initial.json"),
                "--persist",
            ]
        )
        == 0
    )
    capsys.readouterr()
    path = load_configuration(settings).settings.database_path
    job = list_jobs(path)[0]
    revision = get_revision(path, job["id"])
    policy = InferenceBudgetPolicy(
        schema_version=1,
        window_id="synthetic-cache-usage",
        max_calls=1,
        max_reserved_output_tokens=4096,
    )
    calls = []

    async def generate(self, request):
        calls.append(request)
        return ProviderResponse(
            json.dumps(dict.fromkeys(JobExtraction.model_fields)),
            observation(prompt_eval_count=10, eval_count=5),
        )

    monkeypatch.setattr(OllamaProvider, "generate", generate)
    provider = OllamaProvider(OllamaSettings(model="synthetic-model"), ExtractionLimits())

    def run():
        gate = PersistentBudgetGate(path, policy, "extraction")
        result = asyncio.run(
            extract_with_cache(
                path,
                revision,
                provider,
                limits=ExtractionLimits(),
                model_revision="a" * 64,
                budget=gate,
            )
        )
        return result, gate

    first, first_gate = run()
    assert first.cache_status == "stored" and first_gate.report.actual_input_tokens == 10
    before = path.read_bytes()
    second, second_gate = run()
    assert second.cache_status == "hit" and second_gate.report.provider_usage is None
    assert second_gate.report.state == "not_used" and len(calls) == 1
    assert path.read_bytes() == before
    assert read_budget(path, policy).provider_reported_input_tokens == 10
    documents["settings"]["inference_budget"] = policy.model_dump(mode="json")
    write("settings", documents["settings"])
    assert main(["budget", "show", "--config", str(settings)]) == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["schema_version"] == 2
    assert summary["actual_input_tokens"] == 10 and summary["actual_output_tokens"] == 5
    assert summary["actual_cost"] is None


def test_matching_provider_response_keeps_usage_out_of_proposed_candidate_facts(
    ledger, config_files, repository_root, monkeypatch
):
    path, policy = ledger
    profile = load_configuration(config_files[0]).profile

    async def generate(self, request):
        return ProviderResponse(
            json.dumps({"schema_version": 1, "assessments": dict.fromkeys(DIMENSIONS)}),
            observation(prompt_eval_count=10, eval_count=5),
        )

    monkeypatch.setattr(OllamaProvider, "generate", generate)
    gate = PersistentBudgetGate(path, policy, "matching")
    result = asyncio.run(
        propose_matching_local(
            {"job_id": "synthetic", "number": 1, "fingerprint": "a" * 64, "payload": {}},
            profile,
            load_policy(repository_root / "conf/matching.example.yml"),
            settings=OllamaSettings(model="synthetic-model"),
            limits=MatchingProposalLimits(),
            sharing=MatchingLocalSettings(
                share_profile=True, profile_fields=["preferences.target_roles.0"]
            ),
            budget=gate,
        )
    )
    assert result.status == "complete" and result.draft_review["reviewed_by"] is None
    assert gate.report.actual_output_tokens == 5
    assert "provider_usage" not in result.draft_review
