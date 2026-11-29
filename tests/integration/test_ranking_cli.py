import json

import pytest
import yaml
from sqlalchemy import event
from sqlalchemy.engine import Engine

from career_intelligence.cli import main
from career_intelligence.config import load_configuration
from career_intelligence.persistence.sqlite import StorageError, get_latest_revisions, list_jobs


def prepare(config_files, repository_root, capsys, tmp_path):
    settings, docs, write = config_files
    docs["profile"]["skills"] = [{"name": "Python", "evidence": ["Synthetic project record"]}]
    profile_path = write("profile", docs["profile"])
    assert (
        main(
            [
                "collect",
                "--config",
                str(settings),
                "--fixture",
                str(repository_root / "tests/fixtures/greenhouse/ranking.json"),
                "--persist",
            ]
        )
        == 0
    )
    capsys.readouterr()
    database = load_configuration(settings).settings.database_path
    jobs = sorted(list_jobs(database), key=lambda row: row["payload"]["official_application_url"])
    policy = yaml.safe_load(
        (repository_root / "conf/matching.example.yml").read_text(encoding="utf-8")
    )
    policy["weights"] = dict.fromkeys(policy["weights"], 0)
    policy["weights"]["technical_skills"] = 1
    policy["minimum_coverage"] = 1
    policy_path = tmp_path / "ranking-policy.yml"
    policy_path.write_text(yaml.safe_dump(policy), encoding="utf-8")
    paths = []
    for index, job in enumerate(jobs):
        assert (
            main(
                [
                    "jobs",
                    "match",
                    "--config",
                    str(settings),
                    "--job-id",
                    job["id"],
                    "--policy",
                    str(policy_path),
                    "--template",
                ]
            )
            == 0
        )
        document = json.loads(capsys.readouterr().out)
        text = job["payload"]["description"]
        document.update(reviewed_by="synthetic-reviewer", reviewed_on="2026-11-29")
        document["assessments"]["technical_skills"] = {
            "level": 2 if index == 0 else 4,
            "confidence": 0.8,
            "rationale": "Synthetic declared Python skill compared with the task scope",
            "source_evidence": [
                {"text": text, "evidence": {"field": "description", "start": 0, "end": len(text)}}
            ],
            "profile_refs": ["skills.0.name", "skills.0.evidence.0"],
        }
        path = tmp_path / f"review-{index}.yml"
        path.write_text(json.dumps(document), encoding="utf-8")
        paths.append(path)
    args = ["jobs", "rank", "--config", str(settings), "--policy", str(policy_path)]
    return args, paths, jobs, database, profile_path, policy_path


def invoke(args, paths):
    return main([*args, *[value for path in paths for value in ("--review", str(path))]])


def test_cli_recomputes_comparable_ranks_without_network_or_mutating_any_local_state(
    config_files, repository_root, capsys, tmp_path, monkeypatch
):
    args, paths, jobs, database, profile_path, policy_path = prepare(
        config_files, repository_root, capsys, tmp_path
    )

    def forbidden(*args, **kwargs):
        raise AssertionError("Ranking must not instantiate a model")

    monkeypatch.setattr("career_intelligence.analysis.matching.proposals.OllamaProvider", forbidden)
    before = [path.read_bytes() for path in (database, profile_path, policy_path, *paths)]
    reports = []
    for _ in range(2):
        assert invoke(args, paths) == 0
        output = capsys.readouterr()
        result = json.loads(output.out)
        assert not output.err and result["status"] == "complete"
        members = result["comparison_groups"][0]["members"]
        assert [row["job_id"] for row in members] == [jobs[1]["id"], jobs[0]["id"]]
        assert [row["assessment"]["overall_score"] for row in members] == [100, 50]
        assert [row["rank_within_group"] for row in members] == [1, 2]
        assert all(
            row["assessment"]["dimensions"]["compensation"]["assessment"] is None for row in members
        )
        assert "gh_jid=8502" in members[0]["official_application_url"]
        reports.append(result)
    assert reports[0] == reports[1]
    assert [path.read_bytes() for path in (database, profile_path, policy_path, *paths)] == before


@pytest.mark.parametrize(
    "failure,code",
    [
        ("profile", "stale_profile"),
        ("policy", "stale_policy"),
        ("revision", "stale_revision"),
        ("evidence", "assessment_rejected"),
        ("unreviewed", "invalid_review"),
        ("missing_job", "job_unavailable"),
        ("extra_score", "invalid_review"),
    ],
)
def test_partial_rankings_isolate_bad_inputs_and_emit_only_safe_issue_codes(
    failure, code, config_files, repository_root, capsys, tmp_path
):
    args, paths, _, database, _, _ = prepare(config_files, repository_root, capsys, tmp_path)
    data = json.loads(paths[0].read_text())
    if failure in ("profile", "policy"):
        data[f"{failure}_hash"] = "b" * 64
    elif failure == "revision":
        data["revision"] = 99
    elif failure == "evidence":
        data["assessments"]["technical_skills"]["rationale"] = "PRIVATE_NOTE"
        data["assessments"]["technical_skills"]["source_evidence"][0]["text"] = (
            "PRIVATE_UNSUPPORTED"
        )
    elif failure == "unreviewed":
        data["reviewed_by"] = None
    elif failure == "extra_score":
        data["overall_score"] = 100
    else:
        data["job_id"] = "PRIVATE_UNKNOWN_JOB"
    paths[0].write_text(json.dumps(data), encoding="utf-8")
    before = database.read_bytes()
    assert invoke(args, paths) == 3
    output = capsys.readouterr()
    result = json.loads(output.out)
    assert result["status"] == "partial" and result["accepted_count"] == 1
    assert result["issues"] == [{"input_index": 0, "code": code}]
    assert json.loads(output.err) == {"event": "ranking_inputs_rejected", "count": 1}
    assert "PRIVATE_" not in output.out + output.err and database.read_bytes() == before


def test_duplicate_job_reviews_are_all_rejected_and_all_invalid_input_is_not_success(
    config_files, repository_root, capsys, tmp_path
):
    args, paths, _, _, _, _ = prepare(config_files, repository_root, capsys, tmp_path)
    assert invoke(args, [paths[0], paths[0], paths[1]]) == 3
    result = json.loads(capsys.readouterr().out)
    assert result["issues"] == [
        {"input_index": 0, "code": "duplicate_job"},
        {"input_index": 1, "code": "duplicate_job"},
    ]
    assert invoke(args, [tmp_path / "PRIVATE_PATH.json"]) == 1
    output = capsys.readouterr()
    assert (
        json.loads(output.out)["status"] == "failed"
        and "PRIVATE_PATH" not in output.out + output.err
    )


def test_rankings_use_current_revisions_and_retain_all_unknown_valid_reviews(
    config_files, repository_root, capsys, tmp_path
):
    args, paths, _, _, _, _ = prepare(config_files, repository_root, capsys, tmp_path)
    fixture = json.loads((repository_root / "tests/fixtures/greenhouse/ranking.json").read_text())
    fixture["jobs"][0]["content"] += " New requirements."
    changed = tmp_path / "changed.json"
    changed.write_text(json.dumps(fixture), encoding="utf-8")
    assert main(["collect", "--config", args[3], "--fixture", str(changed), "--persist"]) == 0
    capsys.readouterr()
    assert invoke(args, paths) == 3
    result = json.loads(capsys.readouterr().out)
    assert result["issues"] == [{"input_index": 0, "code": "stale_revision"}]
    data = json.loads(paths[1].read_text())
    data["assessments"] = dict.fromkeys(data["assessments"])
    paths[1].write_text(json.dumps(data), encoding="utf-8")
    assert invoke(args, [paths[1]]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["ranked_count"] == 0 and len(result["unranked"]) == 1


def test_batch_selection_is_one_read_only_query_and_omits_unknown_jobs(
    config_files, repository_root, capsys, tmp_path
):
    _, _, jobs, database, _, _ = prepare(config_files, repository_root, capsys, tmp_path)
    queries = []

    def observe(connection, cursor, statement, parameters, context, executemany):
        if "FROM job_revisions JOIN jobs" in statement:
            queries.append(statement)

    before = database.read_bytes()
    event.listen(Engine, "before_cursor_execute", observe)
    try:
        selected = get_latest_revisions(database, {row["id"] for row in jobs} | {"missing"})
    finally:
        event.remove(Engine, "before_cursor_execute", observe)
    assert set(selected) == {row["id"] for row in jobs} and len(queries) == 1
    assert all(row["number"] == 1 for row in selected.values()) and database.read_bytes() == before


def test_batch_bounds_and_missing_database_never_create_runtime_state(
    config_files, capsys, tmp_path
):
    settings, _, _ = config_files
    args = ["jobs", "rank", "--config", str(settings), "--policy", "unused"]
    with pytest.raises(SystemExit) as error:
        invoke(args, [tmp_path / "unused"] * 65)
    assert error.value.code == 2
    assert "at most 64" in capsys.readouterr().err
    absent = tmp_path / "missing.sqlite3"
    assert get_latest_revisions(absent, set()) == {} and not absent.exists()
    with pytest.raises(StorageError):
        get_latest_revisions(absent, {"job"})
    with pytest.raises(StorageError):
        get_latest_revisions(absent, {str(index) for index in range(129)})
    assert not absent.exists()
