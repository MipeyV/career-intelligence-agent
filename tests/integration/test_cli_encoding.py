"""Real process output must survive legacy Windows pipe encodings losslessly."""

import json
import os
import subprocess
import sys

import pytest

from career_intelligence.config import load_configuration
from career_intelligence.persistence.sqlite import list_changes, list_jobs

TEXT = "Synthetic \u2265 research \u6771\u4eac \U0001f9ea"


def legacy_cli(*args, cwd):
    env = dict(os.environ, PYTHONUTF8="0", PYTHONIOENCODING="cp1252:strict")
    env.pop("PYTHONPATH", None)
    return subprocess.run(
        [sys.executable, "-m", "career_intelligence", *args],
        cwd=cwd,
        env=env,
        capture_output=True,
        timeout=20,
    )


@pytest.mark.parametrize("persist", [False, True])
def test_collection_unicode_round_trips_under_cp1252(
    config_files, repository_root, tmp_path, persist
):
    settings = config_files[0]
    document = json.loads(
        (repository_root / "tests/fixtures/greenhouse/initial.json").read_text(encoding="utf-8")
    )
    document["jobs"][0]["title"] = TEXT
    fixture = tmp_path / "unicode.json"
    fixture.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
    args = ["collect", "--config", str(settings), "--fixture", str(fixture)]
    result = legacy_cli(*args, *(["--persist"] if persist else []), cwd=tmp_path)
    assert result.returncode == 0, result.stderr.decode("ascii")
    assert result.stdout.isascii() and b"Traceback" not in result.stderr
    output = json.loads(result.stdout)
    assert output["snapshots"][0]["records"][0]["title"] == TEXT
    path = load_configuration(settings).settings.database_path
    if persist:
        assert TEXT in [row["payload"]["title"] for row in list_jobs(path)]
        before = len(list_changes(path))
        replay = legacy_cli(*args, "--persist", cwd=tmp_path)
        assert replay.returncode == 0 and len(list_changes(path)) == before
    else:
        assert not path.exists()


@pytest.mark.parametrize("cached", [False, True])
def test_proposal_unicode_round_trips_with_and_without_cache(
    config_files, repository_root, tmp_path, cached
):
    settings, docs, write = config_files
    docs["profile"]["skills"] = [{"name": "Python", "evidence": ["Synthetic course project"]}]
    write("profile", docs["profile"])
    collected = legacy_cli(
        "collect",
        "--config",
        str(settings),
        "--fixture",
        str(repository_root / "tests/fixtures/greenhouse/matching.json"),
        "--persist",
        cwd=tmp_path,
    )
    assert collected.returncode == 0
    path = load_configuration(settings).settings.database_path
    job = list_jobs(path)[0]
    document = json.loads(
        (repository_root / "tests/fixtures/matching/proposal.json").read_text(encoding="utf-8")
    )
    document["assessments"]["technical_skills"]["rationale"] = TEXT
    response = tmp_path / "response.json"
    response.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
    args = [
        "jobs",
        "match",
        "--config",
        str(settings),
        "--job-id",
        job["id"],
        "--policy",
        str(repository_root / "conf/matching.example.yml"),
        "--response-fixture",
        str(response),
        *(["--cache"] if cached else []),
    ]
    result = legacy_cli(*args, cwd=tmp_path)
    assert result.returncode == 0, result.stderr.decode("ascii")
    assert result.stdout.isascii()
    output = json.loads(result.stdout)
    proposal = output["result"] if cached else output
    assert proposal["draft_review"]["assessments"]["technical_skills"]["rationale"] == TEXT
    assert proposal["draft_review"]["reviewed_by"] is None
    if cached:
        result = legacy_cli(*args, cwd=tmp_path)
        assert result.returncode == 0
        assert json.loads(result.stdout)["cache_status"] == "hit"


def test_reference_export_survives_cp1252_without_changing_source(
    config_files, repository_root, tmp_path
):
    settings = config_files[0]
    fixture = json.loads(
        (repository_root / "tests/fixtures/greenhouse/initial.json").read_text(encoding="utf-8")
    )
    fixture["jobs"][0]["title"] = TEXT
    path = tmp_path / "unicode-source.json"
    path.write_text(json.dumps(fixture, ensure_ascii=False), encoding="utf-8")
    collected = legacy_cli(
        "collect", "--config", str(settings), "--fixture", str(path), "--persist", cwd=tmp_path
    )
    assert collected.returncode == 0
    database = load_configuration(settings).settings.database_path
    job = next(row for row in list_jobs(database) if row["payload"]["title"] == TEXT)
    before = database.read_bytes()
    result = legacy_cli(
        "jobs",
        "extraction-review",
        "--config",
        str(settings),
        "--job-id",
        job["id"],
        "--template",
        cwd=tmp_path,
    )
    assert result.returncode == 0 and not result.stderr and result.stdout.isascii()
    assert json.loads(result.stdout)["source"]["title"] == TEXT
    assert database.read_bytes() == before
    reference = tmp_path / "unicode-reference.json"
    reference.write_bytes(result.stdout)
    replay = legacy_cli(
        "jobs",
        "extraction-review",
        "--config",
        str(settings),
        "--job-id",
        job["id"],
        "--review",
        str(reference),
        "--response-fixture",
        str(repository_root / "tests/fixtures/extraction/initial-response.json"),
        cwd=tmp_path,
    )
    assert replay.returncode == 0 and not replay.stderr and replay.stdout.isascii()
    assert json.loads(replay.stdout)["comparison"]["status"] == "pending_review"
    assert database.read_bytes() == before
    quote_args = ["jobs", "quote-extraction", "--config", str(settings), "--job-id", job["id"]]
    catalog = legacy_cli(*quote_args, "--catalog", cwd=tmp_path)
    assert catalog.returncode == 0 and catalog.stdout.isascii() and not catalog.stderr
    packet = json.loads(catalog.stdout)
    title_quote = next(q for q in packet["catalog"]["quotes"] if q["evidence"]["field"] == "title")
    wire = packet["response_template"]
    wire["responsibilities"] = {
        "items": [{"quote_id": title_quote["quote_id"]}],
        "empty_quote_id": None,
    }
    wire_path = tmp_path / "quote-wire.json"
    wire_path.write_text(json.dumps(wire), encoding="utf-8")
    resolved = legacy_cli(*quote_args, "--response-fixture", str(wire_path), cwd=tmp_path)
    assert resolved.returncode == 0 and resolved.stdout.isascii() and not resolved.stderr
    # Presence/encoding only; this synthetic category selection is not a semantic annotation.
    assert json.loads(resolved.stdout)["extraction"]["responsibilities"]["items"][0]["text"] == TEXT
    assert database.read_bytes() == before
