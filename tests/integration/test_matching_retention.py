"""Private-cache retention uses synthetic records and preserves all other state."""

import asyncio
import json
import sqlite3

import pytest
from sqlalchemy import event
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from career_intelligence.analysis.matching.service import DIMENSIONS, load_policy
from career_intelligence.cli import main
from career_intelligence.config import (
    InferenceBudgetPolicy,
    MatchingProposalLimits,
    load_configuration,
)
from career_intelligence.persistence.backup import copy_database
from career_intelligence.persistence.cache_retention import (
    prune_extractions,
    prune_matching_proposals,
)
from career_intelligence.persistence.inference_budget import finish_reservation, reserve_budget
from career_intelligence.persistence.sqlite import (
    StorageError,
    Store,
    _writer_lock,
    extraction_cache,
    get_revision,
    list_jobs,
    matching_proposal_cache,
)
from career_intelligence.shared.cache_retention import CachePruneRequest
from career_intelligence.shared.inference_budget import BudgetCharge
from career_intelligence.shared.provider_usage import ProviderUsage
from career_intelligence.workflows.matching_cache import matching_with_cache

OLD = "2026-01-01T00:00:00+00:00"
CUTOFF = "2026-06-01T00:00:00+00:00"
NEW = "2026-12-01T00:00:00+00:00"


def key(number):
    return f"{number:064x}"


@pytest.fixture
def private_cache(config_files, repository_root, capsys):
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
        for table in (extraction_cache, matching_proposal_cache):
            connection.execute(
                table.insert(),
                [
                    {
                        "cache_key": key(i),
                        "job_id": revision["job_id"],
                        "revision": revision["number"],
                        "identity": {},
                        "response": "SYNTHETIC_PRIVATE_RESPONSE",
                        "response_sha256": "a" * 64,
                        "stored_at": stamp,
                    }
                    for i, stamp in enumerate([OLD, NEW, CUTOFF, OLD, NEW], 1)
                ],
            )
    policy = InferenceBudgetPolicy(
        schema_version=1, window_id="private-retention", max_calls=3, max_reserved_output_tokens=300
    )
    for outcome in ("returned", "cancelled", None):
        reservation, _, _ = reserve_budget(
            path, policy, BudgetCharge(kind="matching", request_sha256="b" * 64, output_tokens=100)
        )
        if outcome is not None:
            finish_reservation(
                path,
                policy.window_id,
                reservation,
                outcome,
                usage=ProviderUsage(
                    status="complete", input_tokens=10, output_tokens=5, response_sha256="c" * 64
                ),
            )
    with sqlite3.connect(path) as connection:
        connection.execute("UPDATE collection_runs SET status='running'")
    return settings, path, revision


def contents(path):
    with sqlite3.connect(path) as connection:
        tables = connection.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        return {
            name: sorted(connection.execute(f'SELECT * FROM "{name}"').fetchall(), key=repr)
            for (name,) in tables
        }


def request(**kwargs):
    return CachePruneRequest(before=CUTOFF, **kwargs)


def test_private_preview_is_read_only_and_identifies_selected_cache(private_cache):
    _, path, _ = private_cache
    before, database = contents(path), path.read_bytes()
    result = prune_matching_proposals(path, request())
    assert result.cache_kind == "matching_proposals" and result.mode == "dry_run"
    assert result.scanned == 5 and result.eligible == 2 and result.deleted == 0
    assert result.next_cursor is None and not result.has_more
    assert contents(path) == before and path.read_bytes() == database
    assert "cache_kind" not in prune_extractions(path, request()).model_dump()


def test_private_apply_preserves_extractions_source_running_collection_and_charges(private_cache):
    _, path, _ = private_cache
    before = contents(path)
    result = prune_matching_proposals(path, request(apply=True))
    assert result.deleted == 2 and result.mode == "applied"
    after = contents(path)
    assert [row[0] for row in after.pop("matching_proposal_cache")] == [key(2), key(3), key(5)]
    before.pop("matching_proposal_cache")
    assert after == before
    assert prune_matching_proposals(path, request(apply=True)).deleted == 0


def test_same_keys_in_each_cache_remain_independent(private_cache):
    _, path, _ = private_cache
    before = contents(path)["matching_proposal_cache"]
    assert prune_extractions(path, request(apply=True)).deleted == 2
    assert contents(path)["matching_proposal_cache"] == before
    source = contents(path)["extraction_cache"]
    assert prune_matching_proposals(path, request(apply=True)).deleted == 2
    assert contents(path)["extraction_cache"] == source


def test_private_pagination_counts_inspected_recent_rows_and_resumes(private_cache):
    _, path, _ = private_cache
    first = prune_matching_proposals(path, request(batch_size=1, after_key=key(1), apply=True))
    assert first.scanned == 1 and first.deleted == 0 and first.has_more
    assert first.next_cursor == key(2)
    second = prune_matching_proposals(
        path, request(batch_size=2, after_key=first.next_cursor, apply=True)
    )
    assert second.scanned == 2 and second.deleted == 1 and second.next_cursor == key(4)
    last = prune_matching_proposals(
        path, request(batch_size=2, after_key=second.next_cursor, apply=True)
    )
    assert last.scanned == 1 and not last.has_more and last.next_cursor is None


def test_refreshed_private_entry_is_reselected_at_apply(private_cache):
    _, path, _ = private_cache
    assert prune_matching_proposals(path, request()).eligible == 2
    with sqlite3.connect(path) as connection:
        connection.execute(
            "UPDATE matching_proposal_cache SET stored_at=? WHERE cache_key=?", (NEW, key(1))
        )
    assert prune_matching_proposals(path, request(apply=True)).deleted == 1
    assert key(1) in [row[0] for row in contents(path)["matching_proposal_cache"]]


@pytest.mark.parametrize(
    "stamp",
    [
        "SYNTHETIC_PRIVATE_BAD_DATE",
        "2026-01-01",
        "2026-01-01T00:00:00Z",
        "2026-01-01T01:00:00+01:00",
        "x" * 10000,
    ],
)
def test_invalid_private_metadata_refuses_whole_batch_with_safe_cli_error(
    private_cache, stamp, capsys
):
    settings, path, _ = private_cache
    with sqlite3.connect(path) as connection:
        connection.execute(
            "UPDATE matching_proposal_cache SET stored_at=? WHERE cache_key=?", (stamp, key(4))
        )
    before = contents(path)
    assert (
        main(["cache", "prune-matching", "--config", str(settings), "--before", CUTOFF, "--apply"])
        == 1
    )
    output = capsys.readouterr()
    assert (
        not output.out
        and stamp not in output.err
        and "SYNTHETIC_PRIVATE_RESPONSE" not in output.err
    )
    assert contents(path) == before


def test_private_pruning_does_not_load_identity_or_response_payloads(private_cache):
    _, path, _ = private_cache
    with sqlite3.connect(path) as connection:
        connection.execute(
            "UPDATE matching_proposal_cache SET identity='bad-json', response=?", ("x" * 2000000,)
        )
    assert prune_matching_proposals(path, request(apply=True)).deleted == 2


def test_private_apply_uses_existing_lock_preview_does_not(private_cache):
    _, path, _ = private_cache
    with _writer_lock(path.with_name(path.name + ".lock")):
        assert prune_matching_proposals(path, request()).eligible == 2
        with pytest.raises(StorageError):
            prune_matching_proposals(path, request(apply=True))


@pytest.mark.parametrize("failure", ["ABORT", "IGNORE"])
def test_failed_or_partial_private_delete_rolls_back_whole_batch(private_cache, failure):
    _, path, _ = private_cache
    action = "RAISE(ABORT, 'SYNTHETIC_PRIVATE_ERROR')" if failure == "ABORT" else "RAISE(IGNORE)"
    with sqlite3.connect(path) as connection:
        connection.execute(
            "CREATE TRIGGER refuse_private_retention BEFORE DELETE ON matching_proposal_cache "
            "WHEN OLD.cache_key='" + key(4) + "' BEGIN SELECT " + action + "; END"
        )
    before = contents(path)
    with pytest.raises(StorageError):
        prune_matching_proposals(path, request(apply=True))
    assert contents(path) == before


def test_private_commit_failure_preserves_all_rows(private_cache):
    _, path, _ = private_cache
    before = contents(path)

    def fail(connection):
        raise SQLAlchemyError("SYNTHETIC_PRIVATE_COMMIT_ERROR")

    event.listen(Engine, "commit", fail)
    try:
        with pytest.raises(StorageError, match="^Cannot prune matching proposal cache$"):
            prune_matching_proposals(path, request(apply=True))
    finally:
        event.remove(Engine, "commit", fail)
    assert contents(path) == before


@pytest.mark.parametrize("version", [3, 4, 5, 6])
@pytest.mark.parametrize("apply", [False, True])
def test_legacy_without_private_cache_stays_read_only_and_does_not_migrate(
    private_cache, version, apply
):
    _, path, _ = private_cache
    with sqlite3.connect(path) as connection:
        connection.execute("DROP TABLE matching_proposal_cache")
        connection.execute("UPDATE schema_version SET version=?", (version,))
    before = path.read_bytes()
    result = prune_matching_proposals(path, request(apply=apply))
    assert result.scanned == result.deleted == 0 and not result.has_more
    assert path.read_bytes() == before


@pytest.mark.parametrize("damage", ["missing_table", "unsupported_version", "legacy_with_table"])
def test_inconsistent_private_schema_refused_without_changes(private_cache, damage):
    _, path, _ = private_cache
    with sqlite3.connect(path) as connection:
        if damage == "missing_table":
            connection.execute("DROP TABLE matching_proposal_cache")
        else:
            connection.execute(
                "UPDATE schema_version SET version=?",
                (999 if damage == "unsupported_version" else 6,),
            )
    before = contents(path)
    with pytest.raises(StorageError):
        prune_matching_proposals(path, request(apply=True))
    assert contents(path) == before


def test_backup_restore_preserves_post_prune_private_cache_and_full_budget_history(
    private_cache, tmp_path
):
    _, path, _ = private_cache
    before = tmp_path / "before.sqlite3"
    copy_database(path, before)
    assert prune_matching_proposals(path, request(apply=True)).deleted == 2
    backup, restored = tmp_path / "after.sqlite3", tmp_path / "restored.sqlite3"
    copy_database(path, backup)
    copy_database(backup, restored)
    assert contents(restored) == contents(path)
    assert len(contents(before)["matching_proposal_cache"]) == 5
    assert (
        contents(before)["inference_reservations"] == contents(restored)["inference_reservations"]
    )


def test_cli_private_preview_and_apply_report_only_counts_and_cursor(private_cache, capsys):
    settings, path, _ = private_cache
    args = [
        "cache",
        "prune-matching",
        "--config",
        str(settings),
        "--before",
        CUTOFF,
        "--batch-size",
        "2",
    ]
    assert main(args) == 0
    output = capsys.readouterr()
    report = json.loads(output.out)
    assert report["cache_kind"] == "matching_proposals" and report["mode"] == "dry_run"
    assert report["eligible"] == 1 and report["deleted"] == 0 and report["next_cursor"] == key(2)
    assert "SYNTHETIC_PRIVATE_RESPONSE" not in output.out + output.err
    assert main([*args, "--apply"]) == 0
    assert json.loads(capsys.readouterr().out)["deleted"] == 1
    assert main([*args, "--after-key", report["next_cursor"], "--apply"]) == 0
    assert json.loads(capsys.readouterr().out)["deleted"] == 1
    assert len(contents(path)["matching_proposal_cache"]) == 3


@pytest.mark.parametrize(
    "options", [["--batch-size", "0"], ["--after-key", "SYNTHETIC_PRIVATE_BAD_CURSOR"]]
)
def test_cli_private_bad_arguments_are_redacted_before_database_access(
    config_files, options, capsys
):
    assert (
        main(
            [
                "cache",
                "prune-matching",
                "--config",
                str(config_files[0]),
                "--before",
                CUTOFF,
                *options,
            ]
        )
        == 2
    )
    output = capsys.readouterr()
    assert not output.out and "SYNTHETIC_PRIVATE_BAD_CURSOR" not in output.err


def test_private_cache_is_recreated_only_on_explicit_request(
    private_cache, repository_root, tmp_path
):
    settings, path, revision = private_cache
    loaded = load_configuration(settings)
    response = tmp_path / "proposal.json"
    response.write_text(
        json.dumps({"schema_version": 1, "assessments": dict.fromkeys(DIMENSIONS)}),
        encoding="utf-8",
    )

    def invoke():
        return asyncio.run(
            matching_with_cache(
                path,
                revision,
                loaded.profile,
                load_policy(repository_root / "conf/matching.example.yml"),
                fixture=response,
                limits=MatchingProposalLimits(),
            )
        )

    assert invoke().cache_status == "stored"
    report = prune_matching_proposals(
        path, CachePruneRequest(before="9999-01-01T00:00:00Z", apply=True)
    )
    assert report.deleted == 6 and not contents(path)["matching_proposal_cache"]
    assert invoke().cache_status == "stored" and invoke().cache_status == "hit"


def test_private_maximum_batch_continues_after_deleting_all_selected_keys(private_cache):
    _, path, revision = private_cache
    with Store(path, recover_collection=False) as store, store.engine.begin() as connection:
        connection.execute(matching_proposal_cache.delete())
        connection.execute(
            matching_proposal_cache.insert(),
            [
                {
                    "cache_key": key(i),
                    "job_id": revision["job_id"],
                    "revision": revision["number"],
                    "identity": {},
                    "response": "SYNTHETIC_PRIVATE",
                    "response_sha256": "a" * 64,
                    "stored_at": OLD,
                }
                for i in range(1, 1003)
            ],
        )
    before = contents(path)["extraction_cache"]
    first = prune_matching_proposals(path, request(batch_size=1000, apply=True))
    assert first.scanned == first.deleted == 1000 and first.next_cursor == key(1000)
    last = prune_matching_proposals(
        path, request(batch_size=1000, after_key=first.next_cursor, apply=True)
    )
    assert last.deleted == 2 and not last.has_more
    assert contents(path)["extraction_cache"] == before


@pytest.mark.parametrize("bad_key", ["SYNTHETIC_PRIVATE_BAD_KEY", "x" * 10000])
def test_private_invalid_key_refuses_entire_batch(private_cache, bad_key):
    _, path, _ = private_cache
    with sqlite3.connect(path) as connection:
        connection.execute(
            "UPDATE matching_proposal_cache SET cache_key=? WHERE cache_key=?", (bad_key, key(4))
        )
    before = contents(path)
    with pytest.raises(StorageError):
        prune_matching_proposals(path, request(apply=True))
    assert contents(path) == before


def test_private_sql_reads_bounded_metadata_and_deletes_only_selected_table(private_cache):
    _, path, _ = private_cache
    statements = []

    def record(connection, cursor, statement, parameters, context, many):
        statements.append(statement)

    event.listen(Engine, "before_cursor_execute", record)
    try:
        assert prune_matching_proposals(path, request(apply=True)).deleted == 2
    finally:
        event.remove(Engine, "before_cursor_execute", record)
    assert sum(sql == "BEGIN" for sql in statements) == 1
    assert sum(sql.startswith("DELETE FROM matching_proposal_cache") for sql in statements) == 1
    assert not any(
        "extraction_cache" in sql or "UPDATE" in sql or "ALTER" in sql for sql in statements
    )
    assert not any(
        "matching_proposal_cache.response" in sql or "matching_proposal_cache.identity" in sql
        for sql in statements
    )
