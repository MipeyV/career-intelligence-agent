import asyncio
import json
import sqlite3
import subprocess
import sys
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError
from sqlalchemy import event
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from career_intelligence.analysis.extraction import JobExtraction, extract_revision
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
    StorageError,
    Store,
    get_revision,
    list_changes,
    list_jobs,
)
from career_intelligence.providers.budgeted import BudgetedProvider
from career_intelligence.providers.contracts import BudgetUnavailableError, ProviderRequest
from career_intelligence.providers.ollama import OllamaProvider
from career_intelligence.workflows.budgets import PersistentBudgetGate
from career_intelligence.workflows.extraction import extract_with_cache

STAMP = datetime(2026, 11, 29, 12, tzinfo=UTC)


def policy(**updates):
    return InferenceBudgetPolicy.model_validate(
        {
            "schema_version": 1,
            "window_id": "synthetic-window",
            "max_calls": 2,
            "max_reserved_output_tokens": 8192,
            **updates,
        }
    )


def gate(path, limits=None, kind="extraction"):
    return PersistentBudgetGate(path, limits or policy(), kind, clock=lambda: STAMP)


def records(path):
    with sqlite3.connect(path) as connection:
        return connection.execute("SELECT * FROM inference_reservations ORDER BY id").fetchall()


@pytest.fixture
def budget_job(config_files, repository_root, capsys):
    settings, docs, write = config_files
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
    config = load_configuration(settings)
    path = config.settings.database_path
    job = next(row for row in list_jobs(path) if row["payload"]["title"] == "Research Engineer")
    return settings, docs, write, config, path, get_revision(path, job["id"])


def local(monkeypatch, callback=None):
    calls = []

    async def generate(self, request):
        calls.append(request)
        if callback:
            return await callback(request)
        return json.dumps(dict.fromkeys(JobExtraction.model_fields))

    monkeypatch.setattr(OllamaProvider, "generate", generate)
    return OllamaProvider(OllamaSettings(model="synthetic-model"), ExtractionLimits()), calls


def extract(data, provider, budget):
    return asyncio.run(
        extract_revision(
            data[-1],
            BudgetedProvider(provider, budget),
            provider_name="ollama",
            limits=ExtractionLimits(),
            model_name="synthetic-model",
        )
    )


@pytest.mark.parametrize(
    "updates",
    [
        {"schema_version": True},
        {"max_calls": True},
        {"max_calls": -1},
        {"max_calls": 1000001},
        {"max_reserved_output_tokens": -1},
        {"max_reserved_output_tokens": 1.5},
        {"max_reserved_output_tokens": 1000000000001},
        {"window_id": "PRIVATE/invalid"},
        {"window_id": ""},
        {"window_id": "a" * 65},
        {"price": 1},
    ],
)
def test_budget_policy_is_strict_and_explicit(updates):
    with pytest.raises(ValidationError):
        policy(**updates)


def test_reservation_commits_before_provider_and_does_not_hold_writer_lock(budget_job, monkeypatch):
    path = budget_job[-2]

    async def check(request):
        usage = read_budget(path, policy())
        assert (
            usage.calls_reserved == 1 and usage.output_tokens_reserved == request.max_output_tokens
        )
        with Store(path, recover_collection=False):
            pass
        with sqlite3.connect(path) as connection:
            assert connection.execute("SELECT status FROM inference_reservations").fetchone() == (
                "reserved",
            )
        return json.dumps(dict.fromkeys(JobExtraction.model_fields))

    provider, calls = local(monkeypatch, check)
    budget = gate(path)
    before = list_jobs(path), list_changes(path)
    result = extract(budget_job, provider, budget)
    assert result.status == "complete" and budget.report.state == "returned" and len(calls) == 1
    assert (
        budget.report.actual_input_tokens
        is budget.report.actual_output_tokens
        is budget.report.actual_cost
        is None
    )
    assert (list_jobs(path), list_changes(path)) == before
    with sqlite3.connect(path) as connection:
        assert connection.execute(
            "SELECT reserved_at, finished_at FROM inference_reservations"
        ).fetchone() == (STAMP.isoformat(), STAMP.isoformat())


@pytest.mark.parametrize(
    "caps,reason",
    [
        ({"max_calls": 0}, "call_limit"),
        ({"max_reserved_output_tokens": 4095}, "output_limit"),
    ],
)
def test_exhaustion_prevents_provider_attempt_before_any_preflight(
    caps, reason, budget_job, monkeypatch
):
    provider, calls = local(monkeypatch)
    budget = gate(budget_job[-2], policy(**caps))
    result = extract(budget_job, provider, budget)
    assert result.status == "budget_exhausted" and result.provider_attempts == 0
    assert budget.report.reason == reason and not calls and not records(budget_job[-2])


def test_exact_cap_persists_across_invocations_and_policy_edits_cannot_reset_it(
    budget_job, monkeypatch
):
    provider, calls = local(monkeypatch)
    path = budget_job[-2]
    caps = policy(max_calls=1, max_reserved_output_tokens=4096)
    assert extract(budget_job, provider, gate(path, caps)).status == "complete"
    assert extract(budget_job, provider, gate(path, caps)).status == "budget_exhausted"
    increased = policy(max_calls=10, max_reserved_output_tokens=40960)
    changed = gate(path, increased)
    assert extract(budget_job, provider, changed).status == "budget_unavailable"
    assert changed.report.reason == "policy_mismatch" and len(calls) == 1
    assert read_budget(path, increased).status == "policy_mismatch"
    next_window = policy(window_id="synthetic-next", max_calls=1, max_reserved_output_tokens=4096)
    assert extract(budget_job, provider, gate(path, next_window)).status == "complete"
    assert len(calls) == 2 and len(records(path)) == 2


@pytest.mark.parametrize(
    "failure", ["error", "timeout", "cancelled", "invalid_output", "unsupported"]
)
def test_failures_cancellation_and_unsupported_output_never_refund_reservations(
    failure, budget_job, monkeypatch
):
    async def fail(request):
        if failure == "error":
            raise RuntimeError("PRIVATE_PROVIDER_DETAIL")
        if failure == "timeout":
            raise TimeoutError
        if failure == "cancelled":
            raise asyncio.CancelledError
        if failure == "invalid_output":
            return "invalid JSON"
        data = dict.fromkeys(JobExtraction.model_fields)
        data["seniority"] = {
            "text": "PRIVATE_UNSUPPORTED",
            "evidence": {"field": "title", "start": 0, "end": 19},
            "confidence": None,
        }
        return json.dumps(data)

    provider, calls = local(monkeypatch, fail)
    path, caps = budget_job[-2], policy(max_calls=1)
    budget = gate(path, caps)
    if failure == "cancelled":
        with pytest.raises(asyncio.CancelledError):
            extract(budget_job, provider, budget)
    else:
        assert extract(budget_job, provider, budget).status != "complete"
    assert read_budget(path, caps).calls_reserved == 1
    assert read_budget(path, caps).output_tokens_reserved == 4096
    assert extract(budget_job, provider, gate(path, caps)).status == "budget_exhausted"
    assert len(calls) == 1
    with sqlite3.connect(path) as connection:
        row = connection.execute("SELECT status FROM inference_reservations").fetchone()
        assert row == (
            "cancelled"
            if failure == "cancelled"
            else "failed"
            if failure in ("error", "timeout")
            else "returned",
        )


def test_concurrent_last_slot_is_reserved_once_before_either_model_can_complete(
    budget_job, monkeypatch
):
    path, caps = budget_job[-2], policy(max_calls=1)
    provider, calls = local(monkeypatch)

    async def run():
        entered, release = asyncio.Event(), asyncio.Event()

        async def wait(request):
            entered.set()
            await release.wait()
            return json.dumps(dict.fromkeys(JobExtraction.model_fields))

        provider, calls = local(monkeypatch, wait)
        first = asyncio.create_task(
            extract_revision(
                budget_job[-1],
                BudgetedProvider(provider, gate(path, caps)),
                provider_name="ollama",
                limits=ExtractionLimits(),
            )
        )
        await entered.wait()
        second = await extract_revision(
            budget_job[-1],
            BudgetedProvider(provider, gate(path, caps)),
            provider_name="ollama",
            limits=ExtractionLimits(),
        )
        release.set()
        return await first, second, calls

    first, second, calls = asyncio.run(run())
    assert first.status == "complete" and second.status == "budget_exhausted"
    assert len(calls) == len(records(path)) == 1


def test_incomplete_or_failed_ledger_fails_closed_and_completion_failure_keeps_charge(
    budget_job, monkeypatch
):
    provider, calls = local(monkeypatch)
    path = budget_job[-2]

    def fail_insert(connection, cursor, statement, parameters, context, executemany):
        if statement.startswith("INSERT INTO inference_reservations"):
            raise SQLAlchemyError("PRIVATE_SQL")

    event.listen(Engine, "before_cursor_execute", fail_insert)
    try:
        result = extract(budget_job, provider, gate(path))
    finally:
        event.remove(Engine, "before_cursor_execute", fail_insert)
    assert result.status == "budget_unavailable" and not calls and not records(path)

    def fail_finish(connection, cursor, statement, parameters, context, executemany):
        if statement.startswith("UPDATE inference_reservations"):
            raise SQLAlchemyError("PRIVATE_SQL")

    event.listen(Engine, "before_cursor_execute", fail_finish)
    budget = gate(path)
    try:
        result = extract(budget_job, provider, budget)
    finally:
        event.remove(Engine, "before_cursor_execute", fail_finish)
    assert result.status == "complete" and budget.report.state == "recording_failed"
    with sqlite3.connect(path) as connection:
        assert connection.execute("SELECT status FROM inference_reservations").fetchone() == (
            "reserved",
        )
        connection.execute("DROP TABLE inference_reservations")
    assert extract(budget_job, provider, gate(path)).status == "budget_unavailable"
    assert len(calls) == 1


def test_cache_hit_needs_no_reservation_and_denied_refresh_preserves_cached_success(
    budget_job, monkeypatch
):
    path, revision = budget_job[-2:]
    provider, calls = local(monkeypatch)
    caps = policy(max_calls=1)

    def cached(budget, refresh=False):
        return asyncio.run(
            extract_with_cache(
                path,
                revision,
                provider,
                limits=ExtractionLimits(),
                model_revision="a" * 64,
                budget=budget,
                refresh=refresh,
            )
        )

    assert cached(gate(path, caps)).cache_status == "stored"
    before = path.read_bytes()
    hit_gate = gate(path, caps)
    hit = cached(hit_gate)
    assert hit.cache_status == "hit" and hit_gate.report.state == "not_used"
    assert path.read_bytes() == before
    refresh = cached(gate(path, caps), refresh=True)
    assert refresh.result.status == "budget_exhausted" and refresh.result.provider_attempts == 0
    assert cached(gate(path, caps)).cache_status == "hit" and len(calls) == 1


def test_extraction_and_matching_share_one_window_without_profile_text_in_ledger(
    budget_job, repository_root, monkeypatch
):
    path = budget_job[-2]
    provider, calls = local(monkeypatch)
    caps = policy(max_calls=2)
    assert extract(budget_job, provider, gate(path, caps)).status == "complete"
    config = budget_job[3]

    async def matching(request):
        assert "profile_facts" in json.loads(request.content)
        return json.dumps({"schema_version": 1, "assessments": dict.fromkeys(DIMENSIONS)})

    local(monkeypatch, matching)
    profile = config.profile.model_copy(deep=True)
    profile.preferences.objectives = ["PRIVATE_PROFILE_FACT"]
    result = asyncio.run(
        propose_matching_local(
            budget_job[-1],
            profile,
            load_policy(repository_root / "conf/matching.example.yml"),
            settings=provider.settings,
            sharing=MatchingLocalSettings(
                share_profile=True, profile_fields=["preferences.objectives.0"]
            ),
            limits=MatchingProposalLimits(),
            budget=gate(path, caps, "matching"),
        )
    )
    assert result.status == "complete" and result.draft_review["reviewed_by"] is None
    assert extract(budget_job, provider, gate(path, caps)).status == "budget_exhausted"
    assert read_budget(path, caps).calls_reserved == 2
    with sqlite3.connect(path) as connection:
        assert connection.execute(
            "SELECT kind FROM inference_reservations ORDER BY reserved_at, kind"
        ).fetchall() == [("extraction",), ("matching",)]
        assert "PRIVATE_PROFILE_FACT" not in repr(
            connection.execute("SELECT * FROM inference_reservations").fetchall()
        )


def test_budget_is_unused_before_matching_consent_or_input_limits(
    budget_job, repository_root, monkeypatch
):
    provider, calls = local(monkeypatch)
    path = budget_job[-2]
    budget = gate(path)
    result = asyncio.run(
        extract_revision(
            budget_job[-1],
            BudgetedProvider(provider, budget),
            provider_name="ollama",
            limits=ExtractionLimits(max_input_bytes=1),
        )
    )
    assert result.status == "input_limit" and budget.report.state == "not_used"
    matching_gate = gate(path, kind="matching")
    result = asyncio.run(
        propose_matching_local(
            budget_job[-1],
            budget_job[3].profile,
            load_policy(repository_root / "conf/matching.example.yml"),
            settings=provider.settings,
            sharing=MatchingLocalSettings(),
            limits=MatchingProposalLimits(),
            budget=matching_gate,
        )
    )
    assert result.status == "profile_sharing_disabled" and matching_gate.report.state == "not_used"
    assert not calls and not records(path)


def test_read_only_inspection_and_backup_restore_preserve_reservations(
    budget_job, tmp_path, monkeypatch
):
    provider, _ = local(monkeypatch)
    path = budget_job[-2]
    assert extract(budget_job, provider, gate(path)).status == "complete"
    before = path.read_bytes()
    assert read_budget(path, policy()).calls_reserved == 1 and path.read_bytes() == before
    backup, restored = tmp_path / "backup.sqlite3", tmp_path / "restored.sqlite3"
    copy_database(path, backup)
    copy_database(backup, restored)
    assert records(path) == records(restored)
    assert read_budget(restored, policy()) == read_budget(path, policy())
    missing = tmp_path / "missing.sqlite3"
    assert read_budget(missing, policy()).status == "not_started" and not missing.exists()


def test_durable_reservation_survives_a_process_ending_without_completion(budget_job):
    path = budget_job[-2]
    script = """
import sys
from pathlib import Path
from career_intelligence.config import InferenceBudgetPolicy
from career_intelligence.workflows.budgets import PersistentBudgetGate
from career_intelligence.providers.contracts import ProviderRequest
policy = InferenceBudgetPolicy(schema_version=1, window_id='synthetic-window',
    max_calls=1, max_reserved_output_tokens=4096)
gate = PersistentBudgetGate(Path(sys.argv[1]), policy, 'extraction')
gate.reserve(ProviderRequest('synthetic', 'public', '{}', 4096))
"""
    completed = subprocess.run(
        [sys.executable, "-c", script, str(path)], text=True, capture_output=True, timeout=20
    )
    assert completed.returncode == 0, completed.stderr
    assert (
        read_budget(path, policy(max_calls=1, max_reserved_output_tokens=4096)).calls_reserved == 1
    )
    with sqlite3.connect(path) as connection:
        assert connection.execute("SELECT status FROM inference_reservations").fetchone() == (
            "reserved",
        )


def test_budget_cli_reports_caps_and_blocks_exhausted_model_without_harming_discovery(
    budget_job, capsys, monkeypatch
):
    settings, docs, write, _, path, revision = budget_job
    docs["settings"].update(
        ollama={"model": "synthetic-model"},
        inference_budget=policy(max_calls=1).model_dump(mode="json"),
    )
    write("settings", docs["settings"])
    provider, calls = local(monkeypatch)
    before = path.read_bytes()
    assert main(["budget", "show", "--config", str(settings)]) == 0
    assert json.loads(capsys.readouterr().out)["usage"]["status"] == "not_started"
    assert path.read_bytes() == before
    args = [
        "jobs",
        "extract",
        "--config",
        str(settings),
        "--job-id",
        revision["job_id"],
        "--ollama",
    ]
    assert main(args) == 0
    success = json.loads(capsys.readouterr().out)
    assert success["budget"]["state"] == "returned" and success["result"]["status"] == "complete"
    assert main(args) == 1
    output = capsys.readouterr()
    refused = json.loads(output.out)
    assert (
        refused["result"]["status"] == "budget_exhausted"
        and refused["result"]["provider_attempts"] == 0
    )
    assert len(calls) == 1 and "inference_budget_failed" in output.err
    assert main(["jobs", "list", "--config", str(settings)]) == 0
    assert isinstance(json.loads(capsys.readouterr().out)["jobs"], list)


def test_budget_gate_snapshots_policy_and_refuses_invalid_requests(budget_job):
    caps = policy()
    budget = gate(budget_job[-2], caps)
    caps.max_calls = 0
    budget.reserve(ProviderRequest("public", "synthetic", "{}", 4096))
    assert budget.report.state == "reserved"
    with pytest.raises(BudgetUnavailableError):
        budget.reserve(ProviderRequest("public", "synthetic", "{}", 4096))
    invalid = gate(budget_job[-2])
    with pytest.raises(BudgetUnavailableError):
        invalid.reserve(ProviderRequest("public", "synthetic", "{}", -1))
    assert invalid.report.reason == "invalid_request"


def test_output_cap_is_independent_of_call_cap(budget_job, monkeypatch):
    provider, calls = local(monkeypatch)
    path, caps = budget_job[-2], policy(max_calls=10, max_reserved_output_tokens=4096)
    assert extract(budget_job, provider, gate(path, caps)).status == "complete"
    refused = gate(path, caps)
    assert extract(budget_job, provider, refused).status == "budget_exhausted"
    assert refused.report.reason == "output_limit" and len(calls) == 1


def test_two_processes_cannot_overdraw_the_last_slot(budget_job):
    path = budget_job[-2]
    script = """
import sys
from pathlib import Path
from career_intelligence.config import InferenceBudgetPolicy
from career_intelligence.workflows.budgets import PersistentBudgetGate
from career_intelligence.providers.contracts import (
    BudgetExhaustedError, BudgetUnavailableError, ProviderRequest,
)
policy = InferenceBudgetPolicy(schema_version=1, window_id='synthetic-window',
    max_calls=1, max_reserved_output_tokens=4096)
try:
    PersistentBudgetGate(Path(sys.argv[1]), policy, 'extraction').reserve(
        ProviderRequest('public', 'synthetic', '{}', 4096))
    print('reserved')
except (BudgetExhaustedError, BudgetUnavailableError):
    print('blocked')
"""
    children = [
        subprocess.Popen(
            [sys.executable, "-c", script, str(path)],
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        for _ in range(2)
    ]
    results = [child.communicate(timeout=20) for child in children]
    assert all(child.returncode == 0 for child in children), results
    assert sorted(out.strip() for out, _ in results) == ["blocked", "reserved"]
    assert len(records(path)) == 1


@pytest.mark.parametrize("damage", ["policy_hash", "overdrawn"])
def test_damaged_budget_rows_cannot_grant_more_attempts(damage, budget_job, monkeypatch):
    provider, calls = local(monkeypatch)
    path = budget_job[-2]
    extract(budget_job, provider, gate(path))
    with sqlite3.connect(path) as connection:
        if damage == "policy_hash":
            connection.execute("UPDATE inference_windows SET policy_sha256=?", ("b" * 64,))
        else:
            for identifier in ("manual-a", "manual-b"):
                connection.execute(
                    "INSERT INTO inference_reservations (id, window_id, kind, request_sha256, "
                    "output_tokens, status, reserved_at, finished_at) "
                    "SELECT ?, window_id, kind, request_sha256, output_tokens, status, "
                    "reserved_at, finished_at FROM inference_reservations LIMIT 1",
                    (identifier,),
                )
    assert extract(budget_job, provider, gate(path)).status == "budget_unavailable"
    assert len(calls) == 1


def test_budget_writes_preserve_interrupted_collection_markers(budget_job, monkeypatch):
    provider, _ = local(monkeypatch)
    path = budget_job[-2]
    with sqlite3.connect(path) as connection:
        connection.execute("UPDATE collection_runs SET status='running'")
    assert extract(budget_job, provider, gate(path)).status == "complete"
    with sqlite3.connect(path) as connection:
        assert connection.execute("SELECT DISTINCT status FROM collection_runs").fetchall() == [
            ("running",)
        ]


@pytest.mark.parametrize("fail_migration", [False, True])
def test_legacy_four_reads_stay_read_only_and_budget_migration_is_atomic(
    fail_migration, budget_job, monkeypatch
):
    provider, calls = local(monkeypatch)
    path = budget_job[-2]
    with sqlite3.connect(path) as connection:
        connection.execute("DROP TABLE inference_reservations")
        connection.execute("DROP TABLE inference_windows")
        connection.execute("DROP TABLE matching_proposal_cache")
        connection.execute("UPDATE schema_version SET version=4")
    before = path.read_bytes()
    assert read_budget(path, policy()).status == "not_started" and path.read_bytes() == before
    jobs, changes = list_jobs(path), list_changes(path)

    def fail(connection, cursor, statement, parameters, context, executemany):
        if "CREATE TABLE inference_reservations" in statement:
            raise SQLAlchemyError("PRIVATE_MIGRATION")

    if fail_migration:
        event.listen(Engine, "before_cursor_execute", fail)
    try:
        result = extract(budget_job, provider, gate(path))
    finally:
        if fail_migration:
            event.remove(Engine, "before_cursor_execute", fail)
    assert (list_jobs(path), list_changes(path)) == (jobs, changes)
    if fail_migration:
        assert result.status == "budget_unavailable" and not calls
        with sqlite3.connect(path) as connection:
            assert connection.execute("SELECT version FROM schema_version").fetchone() == (4,)
            assert (
                connection.execute(
                    "SELECT name FROM sqlite_master WHERE name='inference_windows'"
                ).fetchall()
                == []
            )
    else:
        assert result.status == "complete" and len(calls) == 1


def test_matching_cli_obeys_same_exhausted_budget_and_requires_no_new_consent(
    budget_job, repository_root, capsys, monkeypatch
):
    settings, docs, write, _, path, revision = budget_job
    docs["settings"].update(
        ollama={"model": "synthetic-model"},
        inference_budget=policy(max_calls=0).model_dump(mode="json"),
        matching_local={"share_profile": True, "profile_fields": ["preferences.target_roles.0"]},
    )
    write("settings", docs["settings"])
    _, calls = local(monkeypatch)
    assert (
        main(
            [
                "jobs",
                "match",
                "--config",
                str(settings),
                "--job-id",
                revision["job_id"],
                "--policy",
                str(repository_root / "conf/matching.example.yml"),
                "--ollama",
            ]
        )
        == 1
    )
    output = capsys.readouterr()
    result = json.loads(output.out)
    assert (
        result["budget"]["state"] == "exhausted"
        and result["result"]["status"] == "budget_exhausted"
    )
    assert result["result"]["provider_attempts"] == 0 and not calls and not records(path)


def test_fixture_replay_and_deterministic_commands_do_not_use_model_budget(
    budget_job, repository_root, capsys
):
    settings, docs, write, _, path, revision = budget_job
    docs["settings"]["inference_budget"] = policy(max_calls=0).model_dump(mode="json")
    write("settings", docs["settings"])
    assert (
        main(
            [
                "jobs",
                "extract",
                "--config",
                str(settings),
                "--job-id",
                revision["job_id"],
                "--response-fixture",
                str(repository_root / "tests/fixtures/extraction/initial-response.json"),
            ]
        )
        == 0
    )
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "complete" and "budget" not in result
    assert not records(path) and read_budget(path, policy(max_calls=0)).status == "not_started"


def test_budget_show_requires_valid_configuration_and_is_safe_on_missing_database(
    config_files, capsys
):
    settings, docs, write = config_files
    assert main(["budget", "show", "--config", str(settings)]) == 2
    output = capsys.readouterr()
    assert not output.out and json.loads(output.err)["event"] == "configuration_error"
    docs["settings"]["inference_budget"] = policy(max_calls=0).model_dump(mode="json")
    write("settings", docs["settings"])
    assert main(["budget", "show", "--config", str(settings)]) == 0
    assert json.loads(capsys.readouterr().out)["usage"]["calls_reserved"] == 0
    assert not load_configuration(settings).settings.database_path.exists()


def test_zero_cap_is_recorded_without_a_reservation_and_cannot_be_edited_in_place(
    budget_job, monkeypatch
):
    provider, calls = local(monkeypatch)
    path = budget_job[-2]
    zero = gate(path, policy(max_calls=0))
    assert extract(budget_job, provider, zero).status == "budget_exhausted"
    changed = gate(path, policy())
    assert extract(budget_job, provider, changed).status == "budget_unavailable"
    assert changed.report.reason == "policy_mismatch" and not calls and not records(path)


def test_completion_replay_is_idempotent_and_cannot_rewrite_terminal_state(budget_job):
    path = budget_job[-2]
    budget = gate(path)
    budget.reserve(ProviderRequest("public", "synthetic", "{}", 64))
    identifier = budget.report.reservation_id
    finish_reservation(path, policy().window_id, identifier, "returned", finished_at=STAMP)
    before = records(path)
    finish_reservation(path, policy().window_id, identifier, "returned")
    assert records(path) == before
    with pytest.raises(StorageError, match="already completed"):
        finish_reservation(path, policy().window_id, identifier, "failed")
    assert records(path) == before and read_budget(path, policy()).calls_reserved == 1
