"""Explicit local mode gates, shared budget and source preservation on synthetic SQLite."""

import json
import sqlite3

import pytest

from career_intelligence.cli import main
from career_intelligence.config import load_configuration
from career_intelligence.persistence.inference_budget import read_budget
from career_intelligence.persistence.sqlite import list_jobs
from career_intelligence.providers.ollama import OllamaProvider


def rows(path):
    with sqlite3.connect(path) as con:
        names = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        return {
            n: sorted(con.execute('SELECT * FROM "' + n + '"').fetchall(), key=repr)
            for n in names
            if n not in {"inference_windows", "inference_reservations"}
        }


@pytest.fixture
def job(config_files, repository_root, capsys):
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
    path = load_configuration(settings).settings.database_path
    row = next(j for j in list_jobs(path) if j["payload"]["title"] == "Research Engineer")
    args = ["jobs", "quote-extraction-local", "--config", str(settings), "--job-id", row["id"]]
    return args, path, docs, write, settings


@pytest.mark.parametrize("missing", ["model", "budget"])
def test_configuration_gates_precede_provider_and_do_not_change_database(
    job, monkeypatch, capsys, missing
):
    args, path, docs, write, _ = job
    if missing == "budget":
        docs["settings"]["ollama"] = {"model": "synthetic-model"}
    write("settings", docs["settings"])

    async def forbidden(*args):
        raise AssertionError("No provider before configuration gates")

    monkeypatch.setattr(OllamaProvider, "generate", forbidden)
    before = path.read_bytes()
    assert main(args + ["--ollama"]) == 2
    output = capsys.readouterr()
    assert not output.out and json.loads(output.err)["event"] == "configuration_error"
    assert path.read_bytes() == before


def test_explicit_flag_is_mandatory(job, capsys):
    with pytest.raises(SystemExit) as result:
        main(job[0])
    assert result.value.code == 2 and "--ollama" in capsys.readouterr().err


def test_success_changes_only_budget_tables_and_subsequent_call_is_denied(job, monkeypatch, capsys):
    args, path, docs, write, settings = job
    docs["settings"].update(
        ollama={"model": "synthetic-model"},
        inference_budget={
            "schema_version": 1,
            "window_id": "cli-local-quotes",
            "max_calls": 1,
            "max_reserved_output_tokens": 4096,
        },
    )
    write("settings", docs["settings"])
    calls = []

    async def generate(self, request):
        calls.append(request)
        user = json.loads(request.content)
        from career_intelligence.analysis.extraction import JobExtraction

        wire = {
            "schema_version": 1,
            "catalog_sha256": user["catalog_sha256"],
            **dict.fromkeys(JobExtraction.model_fields),
        }
        wire["responsibilities"] = {
            "items": [{"quote_id": user["quotes"][0]["quote_id"]}],
            "empty_quote_id": None,
        }
        return json.dumps(wire)

    monkeypatch.setattr(OllamaProvider, "generate", generate)
    before = rows(path)
    assert main(args + ["--ollama"]) == 0
    output = capsys.readouterr()
    report = json.loads(output.out)
    assert not output.err and report["budget"]["state"] == "returned"
    assert report["review_required"] and report["extraction"]["responsibilities"] is not None
    assert rows(path) == before
    assert main(args + ["--ollama"]) == 1
    output = capsys.readouterr()
    assert json.loads(output.out)["status"] == "budget_exhausted"
    assert len(calls) == 1 and rows(path) == before
    policy = load_configuration(settings).settings.inference_budget
    assert read_budget(path, policy).output_tokens_reserved == 4096


@pytest.mark.parametrize("flag", ["--cache", "--response-fixture", "--catalog"])
def test_local_entry_point_does_not_accept_fixture_or_cache_modes(job, capsys, flag):
    with pytest.raises(SystemExit) as result:
        main(job[0] + ["--ollama", flag])
    assert result.value.code == 2
    capsys.readouterr()
