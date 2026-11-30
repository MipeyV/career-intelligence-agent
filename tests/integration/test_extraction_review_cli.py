"""Reference preparation is read-only, offline and never auto-annotates facts."""

import json

import pytest

from career_intelligence.cli import main
from career_intelligence.config import load_configuration
from career_intelligence.persistence.sqlite import list_changes, list_jobs
from career_intelligence.providers.fixture import FixtureProvider
from career_intelligence.providers.ollama import OllamaProvider


@pytest.fixture
def source_job(config_files, repository_root, capsys, monkeypatch):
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
    job = next(job for job in list_jobs(path) if job["payload"]["title"] == "Research Engineer")

    async def forbidden(*args, **kwargs):
        raise AssertionError("Review commands must never invoke a provider")

    monkeypatch.setattr(OllamaProvider, "generate", forbidden)
    monkeypatch.setattr(FixtureProvider, "generate", forbidden)
    return settings, path, job


def command(source_job):
    settings, _, job = source_job
    return ["jobs", "extraction-review", "--config", str(settings), "--job-id", job["id"]]


def test_template_and_pending_validation_leave_database_bytes_and_source_state_unchanged(
    source_job, tmp_path, capsys
):
    _, path, _ = source_job
    before = path.read_bytes(), list_jobs(path), list_changes(path)
    assert main(command(source_job) + ["--template"]) == 0
    output = capsys.readouterr()
    assert not output.err and output.out.isascii()
    document = json.loads(output.out)
    assert document["reference"]["reviewed_by"] is document["reference"]["reviewed_on"] is None
    assert document["reference"]["annotation_provenance"] == "unreviewed_template"
    assert all(v is None for v in document["reference"]["expected"].values())
    review = tmp_path / "review.json"
    review.write_text(json.dumps(document), encoding="utf-8")
    assert main(command(source_job) + ["--review", str(review)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "pending_review" and not result["human_review_authenticated"]
    assert before == (path.read_bytes(), list_jobs(path), list_changes(path))


def test_declared_reference_is_conditional_and_does_not_enter_matching_or_source_facts(
    source_job, tmp_path, capsys
):
    _, path, _ = source_job
    assert main(command(source_job) + ["--template"]) == 0
    document = json.loads(capsys.readouterr().out)
    source = document["source"]["description"]
    quotation = "Build models & tools."
    start = source.index(quotation)
    reference = document["reference"]
    reference.update(
        annotation_provenance="local_declaration",
        reviewed_by="Synthetic test",
        reviewed_on="2026-11-30",
    )
    reference["expected"]["responsibilities"] = {
        "items": [
            {
                "text": quotation,
                "evidence": {"field": "description", "start": start, "end": start + len(quotation)},
                "confidence": None,
            }
        ],
        "empty_evidence": None,
    }
    review = tmp_path / "reference.json"
    review.write_text(json.dumps(document), encoding="utf-8")
    before = path.read_bytes()
    assert main(command(source_job) + ["--review", str(review)]) == 0
    output = capsys.readouterr()
    result = json.loads(output.out)
    assert not output.err and result["status"] == "declared_review"
    assert result["field_states"]["responsibilities"] == "quoted"
    assert result["human_review_authenticated"] is False
    assert "Synthetic test" not in output.out and path.read_bytes() == before


@pytest.mark.parametrize("change", ["binding", "evidence", "unknown", "malformed"])
def test_invalid_or_stale_reference_is_rejected_without_leaking_content_or_writing(
    source_job, tmp_path, capsys, change
):
    _, path, _ = source_job
    assert main(command(source_job) + ["--template"]) == 0
    document = json.loads(capsys.readouterr().out)
    if change == "binding":
        document["reference"]["revision"] += 1
    elif change == "evidence":
        document["passages"][-1]["text"] = "PRIVATE_INVENTED"
    else:
        document["PRIVATE_KEY"] = "PRIVATE_VALUE"
    review = tmp_path / "reference.json"
    review.write_text(
        "{PRIVATE_VALUE" if change == "malformed" else json.dumps(document), encoding="utf-8"
    )
    before = path.read_bytes()
    assert main(command(source_job) + ["--review", str(review)]) == 2
    output = capsys.readouterr()
    assert output.out == "" and "PRIVATE_" not in output.err
    assert json.loads(output.err)["event"] == "configuration_error"
    assert path.read_bytes() == before


def test_unavailable_revision_is_not_created_by_review_export(source_job, capsys):
    _, path, _ = source_job
    before = path.read_bytes()
    assert main(command(source_job) + ["--revision", "999", "--template"]) == 1
    output = capsys.readouterr()
    assert not output.out and json.loads(output.err)["event"] == "storage_error"
    assert path.read_bytes() == before
