"""Fixture-only quote-ID commands never invoke inference or change source state."""

import json

import pytest

from career_intelligence.cli import main
from career_intelligence.config import load_configuration
from career_intelligence.persistence.sqlite import list_jobs
from career_intelligence.providers.ollama import OllamaProvider


@pytest.fixture
def quote_files(config_files, repository_root, tmp_path, capsys, monkeypatch):
    settings, docs, write = config_files
    docs["settings"]["inference_budget"] = {
        "schema_version": 1,
        "window_id": "quote-fixture-test",
        "max_calls": 0,
        "max_reserved_output_tokens": 0,
    }
    write("settings", docs["settings"])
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
    args = ["jobs", "quote-extraction", "--config", str(settings), "--job-id", job["id"]]
    assert main(args + ["--catalog"]) == 0
    catalog = json.loads(capsys.readouterr().out)
    response = tmp_path / "wire.json"
    values = catalog["response_template"]
    entry = next(q for q in catalog["catalog"]["quotes"] if q["text"] == "Build models & tools.")
    values["responsibilities"] = {
        "items": [{"quote_id": entry["quote_id"]}],
        "empty_quote_id": None,
    }
    response.write_text(json.dumps(values), encoding="utf-8")

    async def forbidden(*args):
        raise AssertionError("Quote-ID contract has no inference path")

    monkeypatch.setattr(OllamaProvider, "generate", forbidden)
    return args, database, response, catalog, docs, write


def test_catalog_and_fixture_resolve_source_quotes_with_no_budget_use(quote_files, capsys):
    args, database, response, catalog, _, _ = quote_files
    before = database.read_bytes()
    assert main(args + ["--catalog"]) == 0
    exported = json.loads(capsys.readouterr().out)
    assert exported["status"] == "catalog" and exported["model_calls"] == 0
    assert exported["review_required"] and exported["extraction"] is None
    assert main(args + ["--response-fixture", str(response)]) == 0
    output = capsys.readouterr()
    assert not output.err and output.out.isascii()
    result = json.loads(output.out)
    fact = result["extraction"]["responsibilities"]["items"][0]
    assert fact == {
        "text": "Build models & tools.",
        "evidence": {"field": "description", "start": 0, "end": 21},
        "confidence": None,
    }
    assert result["catalog_sha256"] == catalog["catalog_sha256"]
    assert result["reviewed_by"] is result["reviewed_on"] is None
    assert result["model_calls"] == 0 and database.read_bytes() == before


@pytest.mark.parametrize(
    "damage,reason",
    [
        ("id", "unknown_quote_id"),
        ("catalog", "catalog_mismatch"),
        ("extra", "schema_invalid"),
        ("json", "json_invalid"),
        ("native", "schema_invalid"),
    ],
)
def test_whole_wire_failure_is_safe_and_read_only(quote_files, capsys, damage, reason):
    args, database, response, _, _, _ = quote_files
    values = json.loads(response.read_bytes())
    if damage == "id":
        values["responsibilities"]["items"][0]["quote_id"] = "q999"
    elif damage == "catalog":
        values["catalog_sha256"] = "b" * 64
    elif damage == "extra":
        values["PRIVATE_KEY"] = "PRIVATE_VALUE"
    elif damage == "native":
        values = {
            "responsibilities": {
                "items": [
                    {
                        "text": "PRIVATE_REPAIR",
                        "evidence": {"field": "description", "start": 0, "end": 1},
                        "confidence": None,
                    }
                ],
                "empty_evidence": None,
            }
        }
    response.write_text(
        "{PRIVATE_BROKEN" if damage == "json" else json.dumps(values), encoding="utf-8"
    )
    before = database.read_bytes()
    assert main(args + ["--response-fixture", str(response)]) == 1
    output = capsys.readouterr()
    result = json.loads(output.out)
    assert result["reason"] == reason and result["extraction"] is None
    assert "PRIVATE_" not in output.out + output.err
    assert json.loads(output.err)["event"] == "quote_extraction_failed"
    assert database.read_bytes() == before


def test_input_budget_blocks_response_lookup_and_catalog_export_without_truncation(
    quote_files, capsys
):
    args, database, response, _, docs, write = quote_files
    docs["settings"]["extraction"] = {"max_input_bytes": 1}
    write("settings", docs["settings"])
    before = database.read_bytes()
    for mode in (["--catalog"], ["--response-fixture", str(response.parent / "DO_NOT_READ")]):
        assert main(args + mode) == 1
        output = capsys.readouterr()
        report = json.loads(output.out)
        assert report["status"] == "input_limit" and report["fixture_read_attempts"] == 0
        assert "catalog" not in report and report["extraction"] is None
    assert database.read_bytes() == before


@pytest.mark.parametrize("flag", ["--ollama", "--cache", "--refresh-cache"])
def test_live_and_cache_flags_are_not_supported(quote_files, capsys, flag):
    args, database, _, _, _, _ = quote_files
    before = database.read_bytes()
    with pytest.raises(SystemExit) as result:
        main(args + ["--catalog", flag])
    assert result.value.code == 2
    assert not capsys.readouterr().out and database.read_bytes() == before


def test_historical_selection_is_explicit_and_unavailable_revisions_are_not_created(
    quote_files, capsys
):
    args, database, _, _, _, _ = quote_files
    before = database.read_bytes()
    assert main(args + ["--revision", "1", "--catalog"]) == 0
    assert json.loads(capsys.readouterr().out)["revision"] == 1
    assert main(args + ["--revision", "999", "--catalog"]) == 1
    output = capsys.readouterr()
    assert not output.out and json.loads(output.err)["event"] == "storage_error"
    assert database.read_bytes() == before
