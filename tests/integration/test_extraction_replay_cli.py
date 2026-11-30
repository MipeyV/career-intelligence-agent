"""Offline CLI replays do not approve annotations or change persistent state."""

import json

import pytest

from career_intelligence.cli import main
from career_intelligence.config import load_configuration
from career_intelligence.persistence.sqlite import list_jobs
from career_intelligence.providers.fixture import SnapshotFixtureProvider
from career_intelligence.providers.ollama import OllamaProvider


@pytest.fixture
def replay_files(config_files, repository_root, tmp_path, capsys, monkeypatch):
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
    database = load_configuration(settings).settings.database_path
    job = next(j for j in list_jobs(database) if j["payload"]["title"] == "Research Engineer")
    args = ["jobs", "extraction-review", "--config", str(settings), "--job-id", job["id"]]
    assert main(args + ["--template"]) == 0
    document = json.loads(capsys.readouterr().out)
    reference = tmp_path / "reference.json"
    response = tmp_path / "response.json"
    response.write_bytes(
        (repository_root / "tests/fixtures/extraction/initial-response.json").read_bytes()
    )
    reference.write_text(json.dumps(document), encoding="utf-8")

    async def forbidden(*args):
        raise AssertionError("Replays must never invoke Ollama")

    monkeypatch.setattr(OllamaProvider, "generate", forbidden)
    return args, database, reference, response, document


@pytest.mark.parametrize("declared", [False, True])
def test_cli_compares_only_declared_known_reference_fields_and_never_writes(
    replay_files, capsys, declared
):
    args, database, reference, response, document = replay_files
    if declared:
        document["reference"].update(
            annotation_provenance="local_declaration",
            reviewed_by="Synthetic fixture declaration",
            reviewed_on="2026-11-30",
        )
        document["reference"]["expected"] = json.loads(response.read_bytes())
        reference.write_text(json.dumps(document), encoding="utf-8")
    before = database.read_bytes()
    assert main(args + ["--review", str(reference), "--response-fixture", str(response)]) == 0
    output = capsys.readouterr()
    report = json.loads(output.out)
    assert not output.err and report["model_calls"] == 0
    assert report["validation"]["status"] == "complete"
    assert report["reference"]["human_review_authenticated"] is False
    assert "Build models" not in output.out and "Synthetic fixture declaration" not in output.out
    if declared:
        assert report["comparison"]["fields"]["responsibilities"]["comparison"] == "same_evidence"
        assert report["comparison"]["fields"]["compensation"]["comparison"] == "reference_unknown"
    else:
        assert report["comparison"] == {"status": "pending_review", "fields": None}
    assert database.read_bytes() == before


def test_a_valid_alternative_quote_is_a_difference_not_cli_failure(replay_files, capsys):
    args, database, reference, response, document = replay_files
    native = json.loads(response.read_bytes())
    document["reference"].update(
        annotation_provenance="local_declaration",
        reviewed_by="Synthetic declaration",
        reviewed_on="2026-11-30",
        expected=native,
    )
    reference.write_text(json.dumps(document), encoding="utf-8")
    native["responsibilities"]["items"][0] = {
        "text": "Evaluate results.",
        "evidence": {"field": "description", "start": 22, "end": 39},
        "confidence": None,
    }
    response.write_text(json.dumps(native), encoding="utf-8")
    before = database.read_bytes()
    assert main(args + ["--review", str(reference), "--response-fixture", str(response)]) == 0
    output = capsys.readouterr()
    assert not output.err
    assert (
        json.loads(output.out)["comparison"]["fields"]["responsibilities"]["comparison"]
        == "different_evidence"
    )
    assert database.read_bytes() == before


@pytest.mark.parametrize("mode", ["json", "schema", "evidence", "missing"])
def test_response_rejections_are_safe_and_preserve_all_database_bytes(replay_files, capsys, mode):
    args, database, reference, response, _ = replay_files
    if mode == "json":
        response.write_bytes(b"{PRIVATE_CONTENT")
    elif mode == "schema":
        response.write_bytes(b'{"PRIVATE_KEY":"PRIVATE_VALUE"}')
    elif mode == "evidence":
        native = json.loads(response.read_bytes())
        native["responsibilities"]["items"][0]["text"] = "PRIVATE_INVENTED"
        response.write_text(json.dumps(native), encoding="utf-8")
    else:
        response = response.parent / "PRIVATE_MISSING_FILE"
    before = database.read_bytes()
    assert main(args + ["--review", str(reference), "--response-fixture", str(response)]) == 1
    output = capsys.readouterr()
    assert "PRIVATE_" not in output.out + output.err
    assert json.loads(output.err)["event"] == "extraction_replay_failed"
    assert json.loads(output.out)["comparison"]["fields"] is None
    assert database.read_bytes() == before


def test_stale_reference_is_rejected_before_response_lookup(replay_files, capsys, monkeypatch):
    args, database, reference, response, document = replay_files
    document["reference"]["revision"] += 1
    reference.write_text(json.dumps(document), encoding="utf-8")

    async def forbidden(*args):
        raise AssertionError("Invalid references must not read a response")

    monkeypatch.setattr(SnapshotFixtureProvider, "generate", forbidden)
    before = database.read_bytes()
    assert main(args + ["--review", str(reference), "--response-fixture", str(response)]) == 2
    output = capsys.readouterr()
    assert not output.out and json.loads(output.err)["event"] == "configuration_error"
    assert database.read_bytes() == before


def test_response_replay_requires_a_selected_review_document(replay_files, capsys):
    args, database, _, response, _ = replay_files
    before = database.read_bytes()
    assert main(args + ["--template", "--response-fixture", str(response)]) == 2
    output = capsys.readouterr()
    assert not output.out and "requires --review" in output.err
    assert database.read_bytes() == before
