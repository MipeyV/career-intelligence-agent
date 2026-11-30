"""Synthetic private-proposal cache contracts; no live inference or private profiles."""

import asyncio
import hashlib
import json
import sqlite3
from copy import deepcopy
from pathlib import Path

import pytest
from sqlalchemy import event
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from career_intelligence.analysis.matching import proposals
from career_intelligence.analysis.matching.service import DIMENSIONS, load_policy
from career_intelligence.cli import main
from career_intelligence.config import (
    InferenceBudgetPolicy,
    MatchingLocalSettings,
    MatchingProposalLimits,
    OllamaSettings,
    load_configuration,
)
from career_intelligence.persistence.backup import copy_database
from career_intelligence.persistence.cache_retention import prune_extractions
from career_intelligence.persistence.inference_budget import read_budget
from career_intelligence.persistence.matching_cache import load_proposal
from career_intelligence.persistence.sqlite import Store, get_revision, list_changes, list_jobs
from career_intelligence.providers.contracts import ProviderResponse
from career_intelligence.providers.ollama import OllamaProvider
from career_intelligence.shared.cache_retention import CachePruneRequest
from career_intelligence.shared.provider_usage import ProviderUsage
from career_intelligence.shared.validation import ConfigurationError
from career_intelligence.workflows.budgets import PersistentBudgetGate
from career_intelligence.workflows.matching_cache import matching_with_cache

DIGEST = "a" * 64


@pytest.fixture
def proposal_job(config_files, repository_root, capsys, tmp_path):
    settings, docs, write = config_files
    docs["profile"]["skills"] = [{"name": "Python", "evidence": ["Synthetic course project"]}]
    write("profile", docs["profile"])
    assert (
        main(
            [
                "collect",
                "--config",
                str(settings),
                "--fixture",
                str(repository_root / "tests/fixtures/greenhouse/matching.json"),
                "--persist",
            ]
        )
        == 0
    )
    capsys.readouterr()
    loaded = load_configuration(settings)
    path = loaded.settings.database_path
    response = tmp_path / "proposal.json"
    response.write_bytes((repository_root / "tests/fixtures/matching/proposal.json").read_bytes())
    return {
        "settings_path": settings,
        "path": path,
        "revision": get_revision(path, list_jobs(path)[0]["id"]),
        "profile": loaded.profile,
        "policy": load_policy(repository_root / "conf/matching.example.yml"),
        "fixture": response,
    }


def run(data, **options):
    values = {key: data[key] for key in ("path", "revision", "profile", "policy", "fixture")}
    values["limits"] = MatchingProposalLimits()
    values.update(options)
    return asyncio.run(matching_with_cache(**values))


def records(path):
    with sqlite3.connect(path) as connection:
        return connection.execute(
            "SELECT * FROM matching_proposal_cache ORDER BY cache_key"
        ).fetchall()


def mock_local(monkeypatch, response=None):
    calls = []

    async def generate(self, request):
        calls.append(request)
        return response or json.dumps(
            {"schema_version": 1, "assessments": dict.fromkeys(DIMENSIONS)}
        )

    monkeypatch.setattr(OllamaProvider, "generate", generate)
    return calls


def local_run(data, **options):
    return run(
        data,
        fixture=None,
        settings=OllamaSettings(model="synthetic"),
        sharing=options.pop(
            "sharing",
            MatchingLocalSettings(
                share_profile=True, profile_fields=["skills.0.name", "skills.0.evidence.0"]
            ),
        ),
        model_revision=options.pop("model_revision", DIGEST),
        **options,
    )


def test_fixture_hit_revalidates_unreviewed_draft_without_mutation(proposal_job):
    data = proposal_job
    first = run(data)
    source = list_jobs(data["path"]), list_changes(data["path"])
    before = data["path"].read_bytes()
    second = run(data)
    assert first.cache_status == "stored" and second.cache_status == "hit"
    assert first.cache_key == second.cache_key
    assert second.result.provider_attempts == 0 and second.result.fixture_reads == 1
    assert second.result.review_required and second.result.draft_review["reviewed_by"] is None
    assert second.result.draft_review["reviewed_on"] is None
    assert second.result.draft_review == first.result.draft_review
    assert data["path"].read_bytes() == before
    assert (list_jobs(data["path"]), list_changes(data["path"])) == source
    assert "overall_score" not in second.result.draft_review


@pytest.mark.parametrize(
    "change", ["profile", "policy", "source", "limits", "prompt", "fixture", "runtime"]
)
def test_cache_identity_invalidates_full_inputs(proposal_job, monkeypatch, change):
    data = proposal_job
    first = run(data)
    options = {}
    if change == "profile":
        data["profile"].preferences.target_roles.append("Additional synthetic role")
    elif change == "policy":
        data["policy"].weights["location"] += 1
    elif change == "source":
        data["revision"]["payload"]["title"] += " synthetic"
    elif change == "limits":
        options["limits"] = MatchingProposalLimits(max_span_hints=0)
    elif change == "prompt":
        monkeypatch.setattr(proposals, "PROMPT_VERSION", "synthetic-next-prompt")
    elif change == "fixture":
        data["fixture"].write_bytes(data["fixture"].read_bytes() + b"\n")
    else:
        monkeypatch.setattr(
            "career_intelligence.workflows.matching_cache._runtime",
            lambda _: {"runtime": "changed"},
        )
    second = run(data, **options)
    assert second.cache_key != first.cache_key and second.cache_status == "stored"


@pytest.mark.parametrize(
    "damage", ["response", "digest", "identity", "large_response", "large_identity", "revision"]
)
def test_corrupt_cache_refuses_without_provider_fallback(proposal_job, monkeypatch, damage):
    calls = mock_local(monkeypatch)
    data = proposal_job
    local_run(data)
    with sqlite3.connect(data["path"]) as connection:
        if damage == "response":
            connection.execute("UPDATE matching_proposal_cache SET response='PRIVATE_BAD'")
        elif damage == "digest":
            connection.execute("UPDATE matching_proposal_cache SET response_sha256='bad'")
        elif damage == "identity":
            connection.execute("UPDATE matching_proposal_cache SET identity='{}'")
        elif damage == "large_response":
            connection.execute("UPDATE matching_proposal_cache SET response=?", ("x" * 1048577,))
        elif damage == "large_identity":
            connection.execute("UPDATE matching_proposal_cache SET identity=?", ("x" * 65537,))
        else:
            connection.execute("UPDATE matching_proposal_cache SET revision=99")
    before = data["path"].read_bytes()
    result = local_run(data)
    assert result.cache_status == "rejected" and result.result.provider_attempts == 0
    assert len(calls) == 1 and data["path"].read_bytes() == before


@pytest.mark.parametrize("damage", ["approval", "evidence", "global_score", "empty_dimensions"])
def test_hash_valid_but_unsupported_hit_is_fully_revalidated(proposal_job, monkeypatch, damage):
    data = proposal_job
    calls = mock_local(monkeypatch, data["fixture"].read_text(encoding="utf-8"))
    local_run(data)
    document = json.loads(data["fixture"].read_text(encoding="utf-8"))
    if damage == "approval":
        document["reviewed_by"] = "NOT_APPROVED"
    elif damage == "evidence":
        document["assessments"]["technical_skills"]["source_evidence"][0]["text"] = "invented"
    elif damage == "global_score":
        document["overall_score"] = 100
    else:
        document["assessments"] = {}
    raw = json.dumps(document)
    with sqlite3.connect(data["path"]) as connection:
        connection.execute(
            "UPDATE matching_proposal_cache SET response=?, response_sha256=?",
            (raw, hashlib.sha256(raw.encode()).hexdigest()),
        )
    result = local_run(data)
    assert result.cache_status == "rejected" and result.result.status != "complete"
    assert result.result.draft_review is None and len(calls) == 1


def test_current_consent_input_and_allowlist_gates_precede_cache_lookup(proposal_job, monkeypatch):
    data = proposal_job
    calls = mock_local(monkeypatch)
    local_run(data)
    before = data["path"].read_bytes()

    def forbidden(*args):
        pytest.fail("Cache lookup ran before current gates")

    monkeypatch.setattr("career_intelligence.workflows.matching_cache.load_proposal", forbidden)
    result = local_run(data, sharing=MatchingLocalSettings())
    assert result.result.status == "profile_sharing_disabled" and result.cache_status == "bypassed"
    result = local_run(data, limits=MatchingProposalLimits(max_input_bytes=1))
    assert result.result.status == "input_limit" and result.result.provider_attempts == 0
    with pytest.raises(ConfigurationError):
        local_run(
            data,
            sharing=MatchingLocalSettings(
                share_profile=True, profile_fields=["preferences.private_invalid"]
            ),
        )
    assert len(calls) == 1 and data["path"].read_bytes() == before


@pytest.mark.parametrize("change", ["digest", "model", "allowlist", "unshared_profile"])
def test_local_key_binds_model_sharing_and_entire_profile(proposal_job, monkeypatch, change):
    data = proposal_job
    mock_local(monkeypatch)
    first = local_run(data)
    options = {}
    if change == "digest":
        options["model_revision"] = "b" * 64
    elif change == "model":
        # Change the copied settings through the general workflow entry point.
        second = run(
            data,
            fixture=None,
            settings=OllamaSettings(model="other-synthetic"),
            sharing=MatchingLocalSettings(
                share_profile=True, profile_fields=["skills.0.name", "skills.0.evidence.0"]
            ),
            model_revision=DIGEST,
        )
        assert second.cache_key != first.cache_key and second.cache_status == "stored"
        return
    elif change == "allowlist":
        options["sharing"] = MatchingLocalSettings(
            share_profile=True, profile_fields=["skills.0.name"]
        )
    else:
        data["profile"].preferences.target_roles.append("Not shared")
    second = local_run(data, **options)
    assert second.cache_key != first.cache_key and second.cache_status == "stored"


@pytest.mark.parametrize("digest", [None, "tag", "A" * 64, "b" * 63])
def test_local_digest_required_before_lookup_or_provider(proposal_job, monkeypatch, digest):
    calls = mock_local(monkeypatch)
    with pytest.raises(ConfigurationError):
        local_run(proposal_job, model_revision=digest)
    assert not calls


def test_refresh_is_explicit_and_failed_refresh_keeps_previous_entry(proposal_job, monkeypatch):
    data = proposal_job
    calls = mock_local(monkeypatch)
    local_run(data)
    before = records(data["path"])

    async def invalid(self, request):
        return "{}"

    monkeypatch.setattr(OllamaProvider, "generate", invalid)
    assert local_run(data, refresh=True).result.status == "invalid_output"
    assert records(data["path"]) == before
    assert local_run(data).cache_status == "hit" and len(calls) == 1
    mock_local(monkeypatch)
    assert local_run(data, refresh=True).cache_status == "refreshed"


def test_budget_and_usage_are_not_replayed_on_hit(proposal_job, monkeypatch):
    data = proposal_job
    usage = ProviderUsage(
        status="complete", input_tokens=10, output_tokens=5, response_sha256="c" * 64
    )
    calls = mock_local(
        monkeypatch,
        ProviderResponse(
            json.dumps({"schema_version": 1, "assessments": dict.fromkeys(DIMENSIONS)}), usage
        ),
    )
    policy = InferenceBudgetPolicy(
        schema_version=1,
        window_id="matching-cache-budget",
        max_calls=1,
        max_reserved_output_tokens=4096,
    )
    first = PersistentBudgetGate(data["path"], policy, "matching")
    assert local_run(data, budget=first).cache_status == "stored"
    second = PersistentBudgetGate(data["path"], policy, "matching")
    before = data["path"].read_bytes()
    assert local_run(data, budget=second).cache_status == "hit"
    assert second.report.state == "not_used" and second.report.provider_usage is None
    assert read_budget(data["path"], policy).provider_reported_output_tokens == 5
    assert data["path"].read_bytes() == before and len(calls) == 1
    denied = local_run(
        data, budget=PersistentBudgetGate(data["path"], policy, "matching"), refresh=True
    )
    assert denied.result.status == "budget_exhausted" and denied.result.provider_attempts == 0
    assert local_run(data).cache_status == "hit" and len(calls) == 1


def test_concurrent_misses_first_success_wins_without_lock_during_await(proposal_job, monkeypatch):
    data = proposal_job
    calls = []

    async def generate(self, request):
        calls.append(request)
        with Store(data["path"], recover_collection=False):
            pass
        if len(calls) == 1:
            await asyncio.sleep(0)
        return json.dumps({"schema_version": 1, "assessments": dict.fromkeys(DIMENSIONS)})

    monkeypatch.setattr(OllamaProvider, "generate", generate)

    async def run_both():
        return await asyncio.gather(
            *(
                matching_with_cache(
                    data["path"],
                    data["revision"],
                    data["profile"],
                    data["policy"],
                    limits=MatchingProposalLimits(),
                    settings=OllamaSettings(model="synthetic"),
                    sharing=MatchingLocalSettings(
                        share_profile=True, profile_fields=["skills.0.name"]
                    ),
                    model_revision=DIGEST,
                )
                for _ in range(2)
            )
        )

    results = asyncio.run(run_both())
    assert sorted(item.cache_status for item in results) == ["existing", "stored"]
    assert len(calls) == 2 and len(records(data["path"])) == 1


def test_inputs_are_snapshotted_across_provider_await(proposal_job, monkeypatch):
    data = proposal_job
    original = (
        deepcopy(data["revision"]),
        data["profile"].model_copy(deep=True),
        data["policy"].model_copy(deep=True),
    )

    async def mutate(self, request):
        data["revision"]["payload"]["title"] = "changed"
        data["profile"].preferences.target_roles.append("changed")
        data["policy"].weights["location"] += 1
        await asyncio.sleep(0)
        return json.dumps({"schema_version": 1, "assessments": dict.fromkeys(DIMENSIONS)})

    monkeypatch.setattr(OllamaProvider, "generate", mutate)
    first = local_run(data)
    data["revision"], data["profile"], data["policy"] = original
    assert local_run(data).cache_status == "hit"
    assert first.cache_key == local_run(data).cache_key


@pytest.mark.parametrize("version", [3, 4, 5, 6])
def test_legacy_reads_are_read_only_and_save_migration_preserves_state(proposal_job, version):
    data = proposal_job
    first = run(data)
    with sqlite3.connect(data["path"]) as connection:
        identity = json.loads(
            connection.execute("SELECT identity FROM matching_proposal_cache").fetchone()[0]
        )
        connection.execute("DROP TABLE matching_proposal_cache")
        if version <= 4:
            connection.execute("DROP TABLE inference_reservations")
            connection.execute("DROP TABLE inference_windows")
        if version == 3:
            connection.execute("DROP TABLE extraction_cache")
        if version == 5:
            from career_intelligence.persistence.sqlite import USAGE_COLUMNS

            for name, _ in USAGE_COLUMNS:
                connection.execute("ALTER TABLE inference_reservations DROP COLUMN " + name)
        connection.execute("UPDATE schema_version SET version=?", (version,))
        connection.execute("UPDATE collection_runs SET status='running'")
    # Cache lookup itself does not migrate a supported legacy source database.
    from career_intelligence.shared.analysis_cache import MatchingCacheIdentity

    before = data["path"].read_bytes()
    assert load_proposal(data["path"], MatchingCacheIdentity.model_validate(identity)) is None
    assert data["path"].read_bytes() == before
    assert run(data).cache_status == "stored"
    assert first.cache_key == run(data).cache_key
    with sqlite3.connect(data["path"]) as connection:
        assert connection.execute("SELECT version FROM schema_version").fetchone() == (7,)
        assert connection.execute("SELECT DISTINCT status FROM collection_runs").fetchall() == [
            ("running",)
        ]


def test_migration_failure_rolls_back_and_write_failure_keeps_draft(proposal_job):
    data = proposal_job
    with sqlite3.connect(data["path"]) as connection:
        connection.execute("DROP TABLE matching_proposal_cache")
        connection.execute("UPDATE schema_version SET version=6")

    def fail(connection, cursor, statement, parameters, context, many):
        if "CREATE TABLE matching_proposal_cache" in statement:
            raise SQLAlchemyError("PRIVATE_MIGRATION")

    event.listen(Engine, "before_cursor_execute", fail)
    try:
        result = run(data)
    finally:
        event.remove(Engine, "before_cursor_execute", fail)
    assert result.cache_status == "write_failed" and result.result.status == "complete"
    with sqlite3.connect(data["path"]) as connection:
        assert connection.execute("SELECT version FROM schema_version").fetchone() == (6,)


def test_backup_restore_includes_proposals_and_extraction_pruning_ignores_them(
    proposal_job, tmp_path
):
    data = proposal_job
    run(data)
    before = records(data["path"])
    assert (
        prune_extractions(
            data["path"], CachePruneRequest(before="9999-01-01T00:00:00Z", apply=True)
        ).deleted
        == 0
    )
    assert records(data["path"]) == before
    backup, restored = tmp_path / "backup.sqlite3", tmp_path / "restored.sqlite3"
    copy_database(data["path"], backup)
    copy_database(backup, restored)
    assert run(data, path=restored).cache_status == "hit"
    assert records(restored) == before


@pytest.mark.parametrize("damage", ["missing_table", "bad_version"])
def test_unavailable_cache_never_invokes_provider(proposal_job, monkeypatch, damage):
    data = proposal_job
    calls = mock_local(monkeypatch)
    with sqlite3.connect(data["path"]) as connection:
        if damage == "missing_table":
            connection.execute("DROP TABLE matching_proposal_cache")
        else:
            connection.execute("UPDATE schema_version SET version=999")
    result = local_run(data)
    assert result.cache_status == "unavailable" and result.result.provider_attempts == 0
    assert not calls


def cli_args(data):
    return [
        "jobs",
        "match",
        "--config",
        str(data["settings_path"]),
        "--job-id",
        data["revision"]["job_id"],
        "--policy",
        str(Path(__file__).resolve().parents[2] / "conf/matching.example.yml"),
    ]


def test_cli_opt_in_fixture_cache_keeps_plain_output_stable(proposal_job, capsys):
    data = proposal_job
    args = [*cli_args(data), "--response-fixture", str(data["fixture"])]
    assert main(args) == 0
    plain = json.loads(capsys.readouterr().out)
    assert "cache_status" not in plain
    assert main([*args, "--cache"]) == 0
    first = json.loads(capsys.readouterr().out)
    assert first["cache_status"] == "stored" and first["result"] == plain
    assert main([*args, "--cache"]) == 0
    hit = json.loads(capsys.readouterr().out)
    assert hit["cache_status"] == "hit" and hit["result"]["provider_attempts"] == 0


def test_cli_local_cache_makes_one_attempt_then_zero(
    proposal_job, config_files, capsys, monkeypatch
):
    data = proposal_job
    _, docs, write = config_files
    docs["settings"]["ollama"] = {"model": "synthetic"}
    docs["settings"]["matching_local"] = {
        "share_profile": True,
        "profile_fields": ["skills.0.name"],
    }
    write("settings", docs["settings"])
    calls = mock_local(monkeypatch)
    args = [*cli_args(data), "--ollama", "--cache", "--model-revision", DIGEST]
    for status in ("stored", "hit"):
        assert main(args) == 0
        assert json.loads(capsys.readouterr().out)["cache_status"] == status
    assert len(calls) == 1


@pytest.mark.parametrize("extra", [["--refresh-cache"], ["--model-revision", DIGEST]])
def test_cli_option_dependencies_precede_configuration(proposal_job, extra, capsys):
    with pytest.raises(SystemExit) as exc:
        main([*cli_args(proposal_job), "--response-fixture", "missing.json", *extra])
    assert exc.value.code == 2
    capsys.readouterr()


@pytest.mark.parametrize("failure", ["failure", "timeout", "invalid", "oversized", "cancelled"])
def test_failed_or_cancelled_local_work_never_creates_cache(proposal_job, monkeypatch, failure):
    data = proposal_job

    async def generate(self, request):
        if failure == "failure":
            raise RuntimeError("PRIVATE_PROVIDER_ERROR")
        if failure == "timeout":
            raise TimeoutError
        if failure == "cancelled":
            raise asyncio.CancelledError
        return "x" * 1048577 if failure == "oversized" else "{}"

    monkeypatch.setattr(OllamaProvider, "generate", generate)
    if failure == "cancelled":
        with pytest.raises(asyncio.CancelledError):
            local_run(data)
    else:
        assert local_run(data).result.status != "complete"
    assert not records(data["path"])


def test_fixture_path_not_identity_but_bytes_are_required_on_hit(proposal_job, tmp_path):
    data = proposal_job
    first = run(data)
    copied = tmp_path / "copied.json"
    copied.write_bytes(data["fixture"].read_bytes())
    assert run(data, fixture=copied).cache_key == first.cache_key
    copied.unlink()
    assert run(data, fixture=copied).result.status == "fixture_unavailable"


def test_unshared_reference_cannot_become_a_cached_local_proposal(proposal_job, monkeypatch):
    data = proposal_job
    mock_local(monkeypatch, data["fixture"].read_text(encoding="utf-8"))
    result = local_run(
        data, sharing=MatchingLocalSettings(share_profile=True, profile_fields=["skills.0.name"])
    )
    assert result.result.status == "ungrounded_evidence" and not records(data["path"])


def test_busy_cache_save_retains_valid_draft_and_hit_needs_no_writer(proposal_job):
    data = proposal_job
    with Store(data["path"], recover_collection=False):
        result = run(data)
    assert result.cache_status == "write_failed" and result.result.status == "complete"
    assert not records(data["path"])
    run(data)
    with Store(data["path"], recover_collection=False):
        assert run(data).cache_status == "hit"


def test_local_cli_cache_failure_is_safe_and_makes_no_extra_attempt(
    proposal_job, config_files, capsys, monkeypatch
):
    data = proposal_job
    _, docs, write = config_files
    docs["settings"]["ollama"] = {"model": "synthetic"}
    docs["settings"]["matching_local"] = {
        "share_profile": True,
        "profile_fields": ["skills.0.name"],
    }
    write("settings", docs["settings"])
    calls = mock_local(monkeypatch)
    args = [*cli_args(data), "--ollama", "--cache", "--model-revision", DIGEST]
    assert main(args) == 0
    capsys.readouterr()
    with sqlite3.connect(data["path"]) as connection:
        connection.execute("UPDATE matching_proposal_cache SET response='PRIVATE_CORRUPTION'")
    assert main(args) == 1
    output = capsys.readouterr()
    assert "PRIVATE_CORRUPTION" not in output.out + output.err
    assert json.loads(output.out)["cache_status"] == "rejected"
    assert len(calls) == 1


@pytest.mark.parametrize("mode", ["--template", "--review"])
def test_review_and_template_cannot_use_cache_options(proposal_job, mode, capsys):
    args = [*cli_args(proposal_job), mode]
    if mode == "--review":
        args.append("missing.yml")
    with pytest.raises(SystemExit) as exc:
        main([*args, "--cache"])
    assert exc.value.code == 2
    capsys.readouterr()


def test_unvalidated_limit_model_cannot_expand_cache_reads_or_invoke_provider(
    proposal_job, monkeypatch
):
    calls = mock_local(monkeypatch)
    limits = MatchingProposalLimits().model_copy(update={"max_output_bytes": 1048577})
    with pytest.raises(ConfigurationError):
        local_run(proposal_job, limits=limits)
    assert not calls and not records(proposal_job["path"])
