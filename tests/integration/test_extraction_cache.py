import asyncio
import hashlib
import json
import sqlite3
from copy import deepcopy
from datetime import timedelta

import pytest
from sqlalchemy import event
from sqlalchemy.exc import SQLAlchemyError

from career_intelligence.analysis import extraction
from career_intelligence.analysis.extraction import JobExtraction
from career_intelligence.cli import main
from career_intelligence.collection.models import CollectionPreview, CollectionSnapshot, Posting
from career_intelligence.config import ExtractionLimits, OllamaSettings, load_configuration
from career_intelligence.persistence.backup import copy_database
from career_intelligence.persistence.sqlite import Store, get_revision, list_changes, list_jobs
from career_intelligence.providers.fixture import FixtureProvider
from career_intelligence.providers.ollama import OllamaProvider
from career_intelligence.shared.evidence import source_span_hints
from career_intelligence.workflows.extraction import extract_with_cache

MODEL_REVISION = "a" * 64


@pytest.fixture
def cached_job(config_files, repository_root, capsys, tmp_path):
    settings, _, _ = config_files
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
    job = next(row for row in list_jobs(path) if row["payload"]["title"] == "Research Engineer")
    response = tmp_path / "response.json"
    response.write_bytes(
        (repository_root / "tests/fixtures/extraction/initial-response.json").read_bytes()
    )
    return settings, path, get_revision(path, job["id"]), response


def invoke(data, **options):
    _, path, revision, response = data
    limits = options.pop("limits", ExtractionLimits())
    provider = options.pop("provider", FixtureProvider(response, limits.max_output_bytes))
    return asyncio.run(extract_with_cache(path, revision, provider, limits=limits, **options))


def rows(path):
    with sqlite3.connect(path) as connection:
        return connection.execute("SELECT * FROM extraction_cache ORDER BY cache_key").fetchall()


def mock_local(monkeypatch, response=None):
    calls = []
    response = response or json.dumps(dict.fromkeys(JobExtraction.model_fields))

    async def generate(self, request):
        calls.append(request)
        return response

    monkeypatch.setattr(OllamaProvider, "generate", generate)
    return OllamaProvider(OllamaSettings(model="synthetic-model"), ExtractionLimits()), calls


@pytest.mark.parametrize(
    "damage,reason", [("response", "cache_integrity"), ("table", "cache_unavailable")]
)
def test_cache_diagnostics_are_distinct_and_never_invoke_provider(
    damage, reason, cached_job, monkeypatch
):
    provider, calls = mock_local(monkeypatch)
    first = invoke(cached_job, provider=provider, model_revision=MODEL_REVISION)
    assert first.cache_status == "stored"
    path = cached_job[1]
    with sqlite3.connect(path) as connection:
        if damage == "response":
            connection.execute("UPDATE extraction_cache SET response='PRIVATE_CORRUPTION'")
        else:
            connection.execute("DROP TABLE extraction_cache")
    before = path.read_bytes()
    result = invoke(cached_job, provider=provider, model_revision=MODEL_REVISION)
    assert result.result.diagnostic.reason == reason and result.result.provider_attempts == 0
    assert result.result.extraction is None and len(calls) == 1 and path.read_bytes() == before
    assert "PRIVATE_" not in result.model_dump_json()


def test_fixture_cache_survives_restart_and_revalidates_without_changing_source_state(cached_job):
    _, path, _, _ = cached_job
    jobs, changes = list_jobs(path), list_changes(path)
    first = invoke(cached_job)
    records, database = rows(path), path.read_bytes()
    second = invoke(cached_job)
    assert first.cache_status == "stored" and first.result.provider_attempts == 1
    assert second.cache_status == "hit" and second.result.provider_attempts == 0
    assert first.cache_key == second.cache_key
    assert second.result.extraction == first.result.extraction
    assert second.result.extraction.publication_date is None
    assert rows(path) == records and path.read_bytes() == database
    assert list_jobs(path) == jobs and list_changes(path) == changes


def test_prior_prompt_and_token_hint_entry_is_retained_but_not_reused(cached_job, monkeypatch):
    _, path, _, _ = cached_job
    jobs, changes = list_jobs(path), list_changes(path)
    with monkeypatch.context() as previous:
        previous.setattr(extraction, "PROMPT_VERSION", "job-extraction-v2")
        previous.setattr(extraction, "SYSTEM_PROMPT", "Synthetic prior prompt contract")
        previous.setattr(extraction, "source_passage_hints", source_span_hints)
        old = invoke(cached_job)
    old_rows = rows(path)
    current = invoke(cached_job)
    assert old.cache_status == "stored"
    assert current.result.prompt_version == "job-extraction-v3"
    assert current.cache_status == "stored" and current.cache_key != old.cache_key
    assert current.result.provider_attempts == 1 and old_rows[0] in rows(path)
    assert len(rows(path)) == 2 and invoke(cached_job).cache_status == "hit"
    assert list_jobs(path) == jobs and list_changes(path) == changes


def test_fixture_identity_uses_snapshotted_bytes_instead_of_path(cached_job, tmp_path):
    first = invoke(cached_job)
    _, _, _, response = cached_job
    copy = tmp_path / "copy.json"
    copy.write_bytes(response.read_bytes())
    assert invoke(cached_job, provider=FixtureProvider(copy, 131072)).cache_status == "hit"
    response.write_text(response.read_text() + "\n", encoding="utf-8")
    changed = invoke(cached_job)
    assert changed.cache_status == "stored" and changed.cache_key != first.cache_key
    response.unlink()
    failed = invoke(cached_job)
    assert failed.result.status == "provider_unavailable" and failed.result.provider_attempts == 1


@pytest.mark.parametrize(
    "field,value",
    [
        ("max_span_hints", 0),
        ("max_input_bytes", 65535),
        ("max_output_bytes", 131071),
        ("max_output_tokens", 4095),
        ("timeout_seconds", 29.0),
    ],
)
def test_all_extraction_limits_invalidate_the_cache(field, value, cached_job):
    first = invoke(cached_job)
    second = invoke(cached_job, limits=ExtractionLimits(**{field: value}))
    assert second.cache_status == "stored" and second.cache_key != first.cache_key


@pytest.mark.parametrize(
    "change",
    ["prompt", "prompt_version", "schema", "runtime", "revision", "fingerprint", "job", "text"],
)
def test_request_runtime_and_source_binding_invalidate_before_any_reuse(
    change, cached_job, monkeypatch
):
    first = invoke(cached_job)
    settings, path, revision, response = cached_job
    revision = deepcopy(revision)
    if change == "prompt":
        monkeypatch.setattr(
            "career_intelligence.analysis.extraction.SYSTEM_PROMPT", "Synthetic changed prompt"
        )
    elif change == "prompt_version":
        monkeypatch.setattr(
            "career_intelligence.analysis.extraction.PROMPT_VERSION", "synthetic-v3"
        )
    elif change == "schema":
        original = JobExtraction.model_json_schema
        monkeypatch.setattr(
            JobExtraction,
            "model_json_schema",
            classmethod(lambda cls: {**original(), "description": "Changed schema"}),
        )
    elif change == "runtime":
        monkeypatch.setattr(
            "career_intelligence.workflows.extraction._versions", lambda local: {"test": "changed"}
        )
    elif change == "revision":
        revision["number"] += 1
    elif change == "fingerprint":
        revision["fingerprint"] = "b" * 64
    elif change == "job":
        revision["job_id"] = "other-job"
    else:
        revision["payload"]["title"] += " changed"
    result = invoke((settings, path, revision, response))
    assert result.cache_status != "hit" and result.cache_key != first.cache_key
    assert result.result.provider_attempts == 1


@pytest.mark.parametrize(
    "field,value",
    [
        ("model", "different-model"),
        ("base_url", "http://127.0.0.1:11435"),
        ("num_ctx", 8193),
        ("seed", 1),
        ("max_response_bytes", 2097153),
        ("model_revision", "b" * 64),
        ("provider_limits", ExtractionLimits(max_output_tokens=100)),
    ],
)
def test_local_model_settings_and_declared_revision_are_part_of_the_identity(
    field, value, cached_job, monkeypatch
):
    provider, calls = mock_local(monkeypatch)
    first = invoke(cached_job, provider=provider, model_revision=MODEL_REVISION)
    revision = MODEL_REVISION
    if field == "model_revision":
        revision = value
    elif field == "provider_limits":
        provider = OllamaProvider(provider.settings, value)
    else:
        provider = OllamaProvider(
            provider.settings.model_copy(update={field: value}), provider.limits
        )
    second = invoke(cached_job, provider=provider, model_revision=revision)
    assert first.cache_key != second.cache_key and second.cache_status == "stored"
    assert len(calls) == 2


def test_local_hit_skips_provider_and_refresh_is_explicit(cached_job, monkeypatch):
    provider, calls = mock_local(monkeypatch)
    first = invoke(cached_job, provider=provider, model_revision=MODEL_REVISION)
    before = rows(cached_job[1])
    hit = invoke(cached_job, provider=provider, model_revision="sha256:" + MODEL_REVISION)
    assert hit.cache_status == "hit" and len(calls) == 1 and hit.result.provider_attempts == 0
    assert rows(cached_job[1]) == before
    refreshed = invoke(cached_job, provider=provider, model_revision=MODEL_REVISION, refresh=True)
    assert refreshed.cache_status == "refreshed" and len(calls) == 2
    assert refreshed.cache_key == first.cache_key and len(rows(cached_job[1])) == 1


@pytest.mark.parametrize("failure", ["invalid", "unsupported", "limit", "provider", "timeout"])
def test_failed_outputs_are_never_cached_or_substituted_for_an_old_success(
    failure, cached_job, monkeypatch
):
    provider, _ = mock_local(monkeypatch)
    invoke(cached_job, provider=provider, model_revision=MODEL_REVISION)
    before = rows(cached_job[1])

    async def fail(self, request):
        if failure == "provider":
            raise RuntimeError("PRIVATE_DETAIL")
        if failure == "timeout":
            raise TimeoutError
        if failure == "limit":
            return "x" * 131073
        if failure == "invalid":
            return "not JSON"
        data = dict.fromkeys(JobExtraction.model_fields)
        data["seniority"] = {
            "text": "UNSUPPORTED",
            "evidence": {"field": "title", "start": 0, "end": 11},
            "confidence": None,
        }
        return json.dumps(data)

    monkeypatch.setattr(OllamaProvider, "generate", fail)
    failed = invoke(cached_job, provider=provider, model_revision=MODEL_REVISION, refresh=True)
    assert failed.result.status != "complete" and failed.result.extraction is None
    assert failed.cache_status == "not_stored" and rows(cached_job[1]) == before
    # The old success remains usable, without an automatic retry on failure.
    assert (
        invoke(cached_job, provider=provider, model_revision=MODEL_REVISION).cache_status == "hit"
    )


@pytest.mark.parametrize("damage", ["checksum", "unsupported", "schema", "oversize", "identity"])
def test_corrupt_or_unsupported_cache_is_rejected_without_provider_fallback(
    damage, cached_job, monkeypatch
):
    provider, calls = mock_local(monkeypatch)
    invoke(cached_job, provider=provider, model_revision=MODEL_REVISION)
    path = cached_job[1]
    with sqlite3.connect(path) as connection:
        if damage == "identity":
            connection.execute("UPDATE extraction_cache SET identity='invalid'")
        else:
            data = dict.fromkeys(JobExtraction.model_fields)
            data["seniority"] = {
                "text": "UNSUPPORTED",
                "evidence": {"field": "title", "start": 0, "end": 11},
                "confidence": None,
            }
            payload = json.dumps(data)
            if damage == "schema":
                payload = '{"global_score": 100}'
            elif damage == "oversize":
                payload = " " * 1048577
            digest = (
                "b" * 64 if damage == "checksum" else hashlib.sha256(payload.encode()).hexdigest()
            )
            connection.execute(
                "UPDATE extraction_cache SET response=?, response_sha256=?", (payload, digest)
            )
    before = path.read_bytes()
    rejected = invoke(cached_job, provider=provider, model_revision=MODEL_REVISION)
    assert rejected.cache_status == "rejected" and rejected.result.status != "complete"
    assert rejected.result.provider_attempts == 0 and len(calls) == 1
    assert path.read_bytes() == before
    repaired = invoke(cached_job, provider=provider, model_revision=MODEL_REVISION, refresh=True)
    assert repaired.cache_status == "refreshed" and len(calls) == 2


def test_cache_write_failure_preserves_success_and_source_state(cached_job, monkeypatch):
    provider, calls = mock_local(monkeypatch)
    path = cached_job[1]
    before = list_jobs(path), list_changes(path)

    def fail(connection, cursor, statement, parameters, context, executemany):
        if statement.startswith("INSERT INTO extraction_cache"):
            raise SQLAlchemyError("PRIVATE_SQL")

    from sqlalchemy.engine import Engine

    event.listen(Engine, "before_cursor_execute", fail)
    try:
        result = invoke(cached_job, provider=provider, model_revision=MODEL_REVISION)
    finally:
        event.remove(Engine, "before_cursor_execute", fail)
    assert result.cache_status == "write_failed" and result.result.status == "complete"
    assert len(calls) == 1 and rows(path) == []
    assert (list_jobs(path), list_changes(path)) == before


def test_concurrent_misses_are_not_serialized_across_inference_and_first_commit_wins(
    cached_job, monkeypatch
):
    _, path, revision, _ = cached_job
    provider, calls = mock_local(monkeypatch)

    async def run():
        ready = asyncio.Event()

        async def generate(self, request):
            calls.append(request)
            # A collection writer can acquire the lock during provider execution.
            with Store(path, recover_collection=False):
                pass
            if len(calls) == 2:
                ready.set()
            await ready.wait()
            return json.dumps(dict.fromkeys(JobExtraction.model_fields))

        monkeypatch.setattr(OllamaProvider, "generate", generate)
        return await asyncio.gather(
            *[
                extract_with_cache(
                    path,
                    revision,
                    provider,
                    limits=ExtractionLimits(),
                    model_revision=MODEL_REVISION,
                )
                for _ in range(2)
            ]
        )

    results = asyncio.run(run())
    assert {result.cache_status for result in results} == {"stored", "existing"}
    assert len(calls) == 2 and len(rows(path)) == 1


def test_inputs_are_snapshotted_across_awaits(cached_job, monkeypatch):
    settings, path, revision, response = cached_job
    original = deepcopy(revision)
    provider, _ = mock_local(monkeypatch)
    limits = ExtractionLimits()

    async def generate(self, request):
        revision["payload"]["title"] = "PRIVATE_CHANGED"
        provider.settings.seed = 99
        limits.max_output_tokens = 50
        await asyncio.sleep(0)
        return json.dumps(dict.fromkeys(JobExtraction.model_fields))

    monkeypatch.setattr(OllamaProvider, "generate", generate)
    first = invoke(cached_job, provider=provider, limits=limits, model_revision=MODEL_REVISION)
    next_provider = OllamaProvider(OllamaSettings(model="synthetic-model"), ExtractionLimits())
    hit = invoke(
        (settings, path, original, response), provider=next_provider, model_revision=MODEL_REVISION
    )
    assert hit.cache_status == "hit" and hit.cache_key == first.cache_key


def test_cache_migration_preserves_legacy_read_only_behavior_and_collection_state(cached_job):
    settings, path, revision, response = cached_job
    with sqlite3.connect(path) as connection:
        connection.execute("DROP TABLE inference_reservations")
        connection.execute("DROP TABLE inference_windows")
        connection.execute("DROP TABLE extraction_cache")
        connection.execute("DROP TABLE matching_proposal_cache")
        connection.execute("UPDATE schema_version SET version=3")
        connection.execute("UPDATE collection_runs SET status='running'")
    jobs, changes, before = list_jobs(path), list_changes(path), path.read_bytes()
    args = [
        "jobs",
        "extract",
        "--config",
        str(settings),
        "--job-id",
        revision["job_id"],
        "--response-fixture",
        str(response),
    ]
    assert main(args) == 0 and path.read_bytes() == before
    assert invoke(cached_job).cache_status == "stored"
    with sqlite3.connect(path) as connection:
        assert connection.execute("SELECT version FROM schema_version").fetchone() == (7,)
        assert connection.execute("SELECT DISTINCT status FROM collection_runs").fetchall() == [
            ("running",)
        ]
    assert list_jobs(path) == jobs and list_changes(path) == changes


def test_backup_restore_includes_cached_extractions_without_changing_them(cached_job, tmp_path):
    first = invoke(cached_job)
    settings, path, revision, response = cached_job
    backup, restored = tmp_path / "backup.sqlite3", tmp_path / "restored.sqlite3"
    copy_database(path, backup)
    copy_database(backup, restored)
    before = restored.read_bytes()
    hit = invoke((settings, restored, revision, response))
    assert hit.cache_status == "hit" and hit.cache_key == first.cache_key
    assert rows(path) == rows(restored) and restored.read_bytes() == before


def test_input_limit_and_cancellation_never_store_results(cached_job, monkeypatch):
    result = invoke(cached_job, limits=ExtractionLimits(max_input_bytes=1))
    assert result.cache_status == "bypassed" and result.result.provider_attempts == 0
    provider, _ = mock_local(monkeypatch)

    async def cancelled(self, request):
        raise asyncio.CancelledError

    monkeypatch.setattr(OllamaProvider, "generate", cancelled)
    with pytest.raises(asyncio.CancelledError):
        invoke(cached_job, provider=provider, model_revision=MODEL_REVISION)
    assert rows(cached_job[1]) == []


@pytest.mark.parametrize("model_revision", [None, "mutable-tag", "b" * 65])
def test_cached_local_inference_requires_explicit_revision_before_any_call(
    model_revision, cached_job, monkeypatch
):
    provider, calls = mock_local(monkeypatch)
    from career_intelligence.shared.validation import ConfigurationError

    with pytest.raises(ConfigurationError, match="declared SHA-256"):
        invoke(cached_job, provider=provider, model_revision=model_revision)
    assert not calls and not rows(cached_job[1])


def test_cli_cache_envelope_and_refresh_keep_uncached_output_contract(cached_job, capsys):
    settings, path, revision, response = cached_job
    args = [
        "jobs",
        "extract",
        "--config",
        str(settings),
        "--job-id",
        revision["job_id"],
        "--response-fixture",
        str(response),
    ]
    assert main(args) == 0
    original = json.loads(capsys.readouterr().out)
    assert "cache_status" not in original
    assert main([*args, "--cache"]) == 0
    first = json.loads(capsys.readouterr().out)
    assert first["cache_status"] == "stored" and first["result"] == original
    before = path.read_bytes()
    assert main([*args, "--cache"]) == 0
    output = capsys.readouterr()
    hit = json.loads(output.out)
    assert hit["cache_status"] == "hit" and hit["result"]["provider_attempts"] == 0
    assert not output.err and path.read_bytes() == before
    assert main([*args, "--cache", "--refresh-cache"]) == 0
    assert json.loads(capsys.readouterr().out)["cache_status"] == "refreshed"


@pytest.mark.parametrize("options", [["--refresh-cache"], ["--model-revision", MODEL_REVISION]])
def test_cli_cache_option_dependencies_fail_before_reading_configuration(options, capsys):
    with pytest.raises(SystemExit) as error:
        main(
            [
                "jobs",
                "extract",
                "--config",
                "missing.yml",
                "--job-id",
                "synthetic",
                "--response-fixture",
                "missing.json",
                *options,
            ]
        )
    assert error.value.code == 2 and "requires" in capsys.readouterr().err


def test_cli_reports_cache_integrity_failure_without_printing_cached_content(cached_job, capsys):
    invoke(cached_job)
    settings, path, revision, response = cached_job
    with sqlite3.connect(path) as connection:
        connection.execute("UPDATE extraction_cache SET response='PRIVATE_CORRUPTION'")
    before = path.read_bytes()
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
                str(response),
                "--cache",
            ]
        )
        == 1
    )
    output = capsys.readouterr()
    assert "PRIVATE_CORRUPTION" not in output.out + output.err
    assert json.loads(output.out)["cache_status"] == "rejected"
    assert {json.loads(line)["event"] for line in output.err.splitlines()} == {
        "extraction_cache_failed",
        "extraction_failed",
    }
    assert path.read_bytes() == before


def test_busy_cache_write_is_partial_but_cache_hit_can_remain_read_only(cached_job):
    _, path, _, _ = cached_job
    with Store(path):
        result = invoke(cached_job)
        assert result.result.status == "complete" and result.cache_status == "write_failed"
    assert not rows(path)
    invoke(cached_job)
    with Store(path):
        assert invoke(cached_job).cache_status == "hit"


@pytest.mark.parametrize("damage", ["version", "missing_table"])
def test_damaged_cache_schema_fails_closed_without_inference(damage, cached_job, monkeypatch):
    provider, calls = mock_local(monkeypatch)
    path = cached_job[1]
    with sqlite3.connect(path) as connection:
        if damage == "version":
            connection.execute("UPDATE schema_version SET version=999")
        else:
            connection.execute("DROP TABLE extraction_cache")
    result = invoke(cached_job, provider=provider, model_revision=MODEL_REVISION)
    assert result.cache_status == "unavailable" and result.result.provider_attempts == 0
    assert not calls


def test_failed_migration_rolls_back_without_damaging_legacy_data(cached_job):
    path = cached_job[1]
    with sqlite3.connect(path) as connection:
        connection.execute("DROP TABLE inference_reservations")
        connection.execute("DROP TABLE inference_windows")
        connection.execute("DROP TABLE extraction_cache")
        connection.execute("DROP TABLE matching_proposal_cache")
        connection.execute("UPDATE schema_version SET version=3")
    before = list_jobs(path), list_changes(path)

    def fail(connection, cursor, statement, parameters, context, executemany):
        if "CREATE TABLE extraction_cache" in statement:
            raise SQLAlchemyError("PRIVATE_MIGRATION")

    from sqlalchemy.engine import Engine

    event.listen(Engine, "before_cursor_execute", fail)
    try:
        result = invoke(cached_job)
    finally:
        event.remove(Engine, "before_cursor_execute", fail)
    assert result.cache_status == "write_failed" and result.result.status == "complete"
    assert (list_jobs(path), list_changes(path)) == before
    with sqlite3.connect(path) as connection:
        assert connection.execute("SELECT version FROM schema_version").fetchone() == (3,)
        assert (
            connection.execute(
                "SELECT name FROM sqlite_master WHERE name='extraction_cache'"
            ).fetchall()
            == []
        )


def test_return_to_historical_content_creates_a_distinct_cache_binding(cached_job):
    settings, path, original, response = cached_job
    response.write_text(json.dumps(dict.fromkeys(JobExtraction.model_fields)), encoding="utf-8")
    first = invoke(cached_job)
    post = Posting.model_validate({**original["payload"], "raw_record": {}})
    for hour, description in ((1, "Changed source text."), (2, post.description)):
        stamp = post.observed_at + timedelta(hours=hour)
        changed = post.model_copy(update={"description": description, "observed_at": stamp})
        snapshot = CollectionSnapshot(
            source_key="fixture-board",
            scope_key=f"{post.source_provider}:{post.source_scope}",
            started_at=stamp,
            completed_at=stamp,
            status="complete",
            records=[changed],
        )
        with Store(path) as store:
            store.ingest(CollectionPreview(mode="fixture", snapshots=[snapshot]))
        latest = get_revision(path, original["job_id"])
        result = invoke((settings, path, latest, response))
        assert result.cache_status == "stored" and result.cache_key != first.cache_key
    assert latest["number"] == 3 and latest["fingerprint"] == original["fingerprint"]
    assert invoke(cached_job).cache_status == "hit"
