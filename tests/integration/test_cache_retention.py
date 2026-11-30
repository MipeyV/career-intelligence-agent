"""Synthetic metadata retention; never prune source history or inference charges."""

import asyncio
import json
import sqlite3

import pytest
from sqlalchemy import event
from sqlalchemy.exc import SQLAlchemyError

from career_intelligence.analysis.extraction import JobExtraction
from career_intelligence.cli import main
from career_intelligence.config import ExtractionLimits, InferenceBudgetPolicy, load_configuration
from career_intelligence.persistence.backup import copy_database
from career_intelligence.persistence.cache_retention import prune_extractions
from career_intelligence.persistence.inference_budget import finish_reservation, reserve_budget
from career_intelligence.persistence.sqlite import (
    StorageError,
    Store,
    _writer_lock,
    extraction_cache,
    get_revision,
    list_jobs,
)
from career_intelligence.providers.fixture import FixtureProvider
from career_intelligence.shared.cache_retention import CachePruneRequest
from career_intelligence.shared.inference_budget import BudgetCharge
from career_intelligence.shared.provider_usage import ProviderUsage
from career_intelligence.shared.validation import ConfigurationError
from career_intelligence.workflows.extraction import extract_with_cache

OLD = "2026-01-01T00:00:00+00:00"
CUTOFF = "2026-06-01T00:00:00+00:00"
NEW = "2026-12-01T00:00:00+00:00"


def key(number):
    return f"{number:064x}"


@pytest.fixture
def cache(config_files, repository_root, capsys):
    settings = config_files[0]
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
    revision = get_revision(path, list_jobs(path)[0]["id"])
    with Store(path) as store, store.engine.begin() as connection:
        connection.execute(
            extraction_cache.insert(),
            [
                {
                    "cache_key": key(i),
                    "job_id": revision["job_id"],
                    "revision": revision["number"],
                    "identity": {},
                    "response": "{}",
                    "response_sha256": "a" * 64,
                    "stored_at": stamp,
                }
                for i, stamp in enumerate([OLD, NEW, CUTOFF, OLD, NEW], 1)
            ],
        )
    policy = InferenceBudgetPolicy(
        schema_version=1, window_id="retention-test", max_calls=3, max_reserved_output_tokens=300
    )
    for outcome in ("returned", "cancelled", None):
        reservation, _, _ = reserve_budget(
            path,
            policy,
            BudgetCharge(kind="extraction", request_sha256="b" * 64, output_tokens=100),
        )
        if outcome:
            finish_reservation(
                path,
                policy.window_id,
                reservation,
                outcome,
                usage=ProviderUsage(status="partial", input_tokens=0, response_sha256="c" * 64),
            )
    return settings, path, revision


def contents(path):
    with sqlite3.connect(path) as connection:
        tables = connection.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        # Fixed trusted application schema, not externally supplied table names.
        return {
            name: sorted(connection.execute(f'SELECT * FROM "{name}"').fetchall(), key=repr)
            for (name,) in tables
        }


def request(**kwargs):
    return CachePruneRequest(before=CUTOFF, **kwargs)


def test_preview_is_read_only_and_excludes_equal_cutoff(cache):
    _, path, _ = cache
    before, records = path.read_bytes(), contents(path)
    result = prune_extractions(path, request())
    assert (result.mode, result.scanned, result.eligible, result.deleted) == ("dry_run", 5, 2, 0)
    assert result.has_more is False and result.next_cursor is None
    assert contents(path) == records and path.read_bytes() == before


def test_apply_preserves_all_source_filter_collection_and_budget_rows(cache):
    _, path, _ = cache
    with sqlite3.connect(path) as connection:
        connection.execute("UPDATE collection_runs SET status='running'")
    before = contents(path)
    result = prune_extractions(path, request(apply=True))
    assert result.deleted == result.eligible == 2 and result.mode == "applied"
    after = contents(path)
    assert [row[0] for row in after.pop("extraction_cache")] == [key(2), key(3), key(5)]
    before.pop("extraction_cache")
    assert after == before
    assert prune_extractions(path, request(apply=True)).deleted == 0


@pytest.mark.parametrize("apply", [False, True])
def test_keyset_scans_bounded_batches_even_when_no_old_rows(cache, apply):
    _, path, _ = cache
    first = prune_extractions(path, request(batch_size=1, after_key=key(1), apply=apply))
    assert first.scanned == 1 and first.eligible == first.deleted == 0
    assert first.has_more and first.next_cursor == key(2)
    second = prune_extractions(
        path, request(batch_size=2, after_key=first.next_cursor, apply=apply)
    )
    assert second.scanned == 2 and second.eligible == 1
    assert second.next_cursor == key(4) and second.has_more
    last = prune_extractions(path, request(batch_size=2, after_key=second.next_cursor, apply=apply))
    assert last.scanned == 1 and last.next_cursor is None and not last.has_more
    assert prune_extractions(path, request(after_key=key(99))).scanned == 0


def test_apply_reselects_current_metadata_after_preview(cache):
    _, path, _ = cache
    assert prune_extractions(path, request()).eligible == 2
    with sqlite3.connect(path) as connection:
        connection.execute(
            "UPDATE extraction_cache SET stored_at=? WHERE cache_key=?", (NEW, key(1))
        )
    assert prune_extractions(path, request(apply=True)).deleted == 1
    assert key(1) in [row[0] for row in contents(path)["extraction_cache"]]


@pytest.mark.parametrize(
    "stamp",
    [
        "private-invalid",
        "2026-01-01",
        "2026-01-01T00:00:00",
        "2026-01-01T01:00:00+01:00",
        "2026-01-01T00:00:00Z",
        "x" * 10000,
    ],
)
def test_invalid_metadata_refuses_entire_batch_without_leaking_values(cache, stamp, capsys):
    settings, path, _ = cache
    with sqlite3.connect(path) as connection:
        connection.execute(
            "UPDATE extraction_cache SET stored_at=? WHERE cache_key=?", (stamp, key(4))
        )
    before = contents(path)
    assert main(["cache", "prune", "--config", str(settings), "--before", CUTOFF, "--apply"]) == 1
    output = capsys.readouterr()
    assert not output.out and stamp not in output.err
    assert contents(path) == before


@pytest.mark.parametrize("bad_key", ["A" * 64, "private-invalid", "x" * 10000])
def test_invalid_key_metadata_refuses_batch(cache, bad_key):
    _, path, _ = cache
    with sqlite3.connect(path) as connection:
        connection.execute(
            "UPDATE extraction_cache SET cache_key=? WHERE cache_key=?", (bad_key, key(4))
        )
    before = contents(path)
    with pytest.raises(StorageError):
        prune_extractions(path, request(apply=True))
    assert contents(path) == before


def test_pruning_never_loads_identity_or_response_payload(cache):
    _, path, _ = cache
    with sqlite3.connect(path) as connection:
        connection.execute(
            "UPDATE extraction_cache SET identity='bad-json', response=?", ("x" * 2000000,)
        )
    result = prune_extractions(path, request(apply=True))
    assert result.deleted == 2


def test_apply_uses_writer_lock_but_preview_does_not(cache):
    _, path, _ = cache
    with _writer_lock(path.with_name(path.name + ".lock")):
        assert prune_extractions(path, request()).eligible == 2
        with pytest.raises(StorageError):
            prune_extractions(path, request(apply=True))


def test_failed_delete_rolls_back_entire_batch(cache):
    _, path, _ = cache
    with sqlite3.connect(path) as connection:
        connection.execute(
            "CREATE TRIGGER refuse_retention BEFORE DELETE ON extraction_cache "
            "WHEN OLD.cache_key = '" + key(4) + "' "
            "BEGIN SELECT RAISE(ABORT, 'private-database-error'); END"
        )
    before = contents(path)
    with pytest.raises(StorageError, match="^Cannot prune extraction cache$"):
        prune_extractions(path, request(apply=True))
    assert contents(path) == before


def test_selection_and_deletion_share_one_transaction(cache, monkeypatch):
    _, path, _ = cache
    import career_intelligence.persistence.cache_retention as module

    original = module._engine
    statements = []

    def recording_engine(*args, **kwargs):
        engine = original(*args, **kwargs)
        event.listen(
            engine,
            "before_cursor_execute",
            lambda c, cursor, sql, p, context, many: statements.append(sql),
        )
        return engine

    monkeypatch.setattr(module, "_engine", recording_engine)
    assert prune_extractions(path, request(apply=True)).deleted == 2
    assert sum(sql == "BEGIN" for sql in statements) == 1
    assert not any("UPDATE" in sql or "ALTER" in sql for sql in statements)
    assert not any(
        "extraction_cache.response" in sql or "extraction_cache.identity" in sql
        for sql in statements
    )


@pytest.mark.parametrize("version", [4, 5, 6])
def test_legacy_cache_pruning_does_not_migrate_or_recover_runs(cache, version):
    _, path, _ = cache
    with sqlite3.connect(path) as connection:
        connection.execute("UPDATE schema_version SET version=?", (version,))
    before = contents(path)
    assert prune_extractions(path, request()).eligible == 2
    assert contents(path) == before
    assert prune_extractions(path, request(apply=True)).deleted == 2
    assert contents(path)["schema_version"] == [(version,)]


@pytest.mark.parametrize("apply", [False, True])
def test_schema_three_has_no_cache_and_is_not_migrated(cache, apply):
    _, path, _ = cache
    with sqlite3.connect(path) as connection:
        connection.execute("DROP TABLE extraction_cache")
        connection.execute("UPDATE schema_version SET version=3")
    before = contents(path)
    result = prune_extractions(path, request(apply=apply))
    assert result.scanned == result.deleted == 0 and not result.has_more
    assert contents(path) == before


def test_missing_cache_table_on_newer_schema_is_not_treated_as_empty(cache):
    _, path, _ = cache
    with sqlite3.connect(path) as connection:
        connection.execute("DROP TABLE extraction_cache")
    with pytest.raises(StorageError):
        prune_extractions(path, request(apply=True))


def test_backup_restore_preserves_pruned_cache_and_original_budget_history(cache, tmp_path):
    _, path, _ = cache
    original = tmp_path / "before.sqlite3"
    copy_database(path, original)
    assert prune_extractions(path, request(apply=True)).deleted == 2
    backup, restored = tmp_path / "after.sqlite3", tmp_path / "restored.sqlite3"
    copy_database(path, backup)
    copy_database(backup, restored)
    assert contents(restored) == contents(path)
    assert len(contents(original)["extraction_cache"]) == 5
    assert (
        contents(original)["inference_reservations"] == contents(restored)["inference_reservations"]
    )


def test_pruned_entry_is_recomputed_only_by_explicit_subsequent_extraction(cache, tmp_path):
    _, path, revision = cache
    response = tmp_path / "response.json"
    response.write_text(json.dumps(dict.fromkeys(JobExtraction.model_fields)), encoding="utf-8")
    provider = FixtureProvider(response, 1_048_576)

    def extract():
        return asyncio.run(extract_with_cache(path, revision, provider, limits=ExtractionLimits()))

    assert extract().cache_status == "stored"
    with sqlite3.connect(path) as connection:
        connection.execute("UPDATE extraction_cache SET stored_at=?", (OLD,))
    assert prune_extractions(path, request(apply=True)).deleted == 6
    assert extract().cache_status == "stored"
    assert extract().cache_status == "hit"


def test_cli_preview_apply_paging_and_redacted_output(cache, capsys):
    settings, path, _ = cache
    args = ["cache", "prune", "--config", str(settings), "--before", CUTOFF, "--batch-size", "2"]
    assert main(args) == 0
    preview = json.loads(capsys.readouterr().out)
    assert preview["mode"] == "dry_run" and preview["eligible"] == 1
    assert preview["deleted"] == 0 and preview["next_cursor"] == key(2)
    assert main([*args, "--apply"]) == 0
    assert json.loads(capsys.readouterr().out)["deleted"] == 1
    assert main([*args, "--after-key", preview["next_cursor"], "--apply"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["scanned"] == 2 and result["deleted"] == 1
    assert len(contents(path)["extraction_cache"]) == 3


@pytest.mark.parametrize(
    "extra", [["--batch-size", "0"], ["--batch-size", "1001"], ["--after-key", "private-invalid"]]
)
def test_cli_invalid_arguments_are_redacted_before_storage_access(config_files, extra, capsys):
    assert (
        main(["cache", "prune", "--config", str(config_files[0]), "--before", CUTOFF, *extra]) == 2
    )
    output = capsys.readouterr()
    assert not output.out and "private-invalid" not in output.err


def test_missing_database_is_never_created(tmp_path):
    path = tmp_path / "missing.sqlite3"
    with pytest.raises(StorageError):
        prune_extractions(path, request(apply=True))
    assert not path.exists() and not path.with_name(path.name + ".lock").exists()


def test_unvalidated_typed_request_does_not_reach_database(tmp_path):
    with pytest.raises(ConfigurationError):
        prune_extractions(tmp_path / "missing", request().model_copy(update={"apply": "yes"}))


def test_maximum_batch_is_bounded_and_can_be_resumed_after_deletion(cache):
    _, path, revision = cache
    with Store(path) as store, store.engine.begin() as connection:
        connection.execute(extraction_cache.delete())
        connection.execute(
            extraction_cache.insert(),
            [
                {
                    "cache_key": key(i),
                    "job_id": revision["job_id"],
                    "revision": revision["number"],
                    "identity": {},
                    "response": "{}",
                    "response_sha256": "a" * 64,
                    "stored_at": OLD,
                }
                for i in range(1, 1003)
            ],
        )
    first = prune_extractions(path, request(batch_size=1000, apply=True))
    assert first.scanned == first.deleted == 1000
    assert first.has_more and first.next_cursor == key(1000)
    last = prune_extractions(
        path, request(batch_size=1000, after_key=first.next_cursor, apply=True)
    )
    assert last.scanned == last.deleted == 2 and last.has_more is False


def test_commit_failure_rolls_back_deletions(cache, monkeypatch):
    _, path, _ = cache
    import career_intelligence.persistence.cache_retention as module

    original = module._engine
    before = contents(path)

    def broken_engine(*args, **kwargs):
        engine = original(*args, **kwargs)

        def fail(connection):
            raise SQLAlchemyError("private-commit-error")

        event.listen(engine, "commit", fail)
        return engine

    monkeypatch.setattr(module, "_engine", broken_engine)
    with pytest.raises(StorageError, match="^Cannot prune extraction cache$"):
        prune_extractions(path, request(apply=True))
    assert contents(path) == before


def test_silently_skipped_delete_rolls_back_whole_batch(cache):
    _, path, _ = cache
    with sqlite3.connect(path) as connection:
        connection.execute(
            "CREATE TRIGGER ignore_retention BEFORE DELETE ON extraction_cache "
            "WHEN OLD.cache_key = '" + key(4) + "' "
            "BEGIN SELECT RAISE(IGNORE); END"
        )
    before = contents(path)
    with pytest.raises(StorageError, match="Extraction cache changed during retention"):
        prune_extractions(path, request(apply=True))
    assert contents(path) == before


@pytest.mark.parametrize("version", [1, 2, 8])
def test_unsupported_schemas_are_refused_without_upgrade(cache, version):
    _, path, _ = cache
    with sqlite3.connect(path) as connection:
        connection.execute("UPDATE schema_version SET version=?", (version,))
    before = contents(path)
    with pytest.raises(StorageError):
        prune_extractions(path, request(apply=True))
    assert contents(path) == before


@pytest.mark.parametrize("before", ["private-invalid", "2026-01-01", "0001-01-01T00:00:00+01:00"])
def test_cli_rejects_bad_cutoff_without_database_creation(config_files, before, capsys):
    settings = config_files[0]
    path = load_configuration(settings).settings.database_path
    assert main(["cache", "prune", "--config", str(settings), "--before", before, "--apply"]) == 2
    output = capsys.readouterr()
    assert not output.out and before not in output.err and not path.exists()
