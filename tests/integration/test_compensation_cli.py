import json

import pytest

from career_intelligence.cli import main
from career_intelligence.config import load_configuration
from career_intelligence.persistence.sqlite import list_jobs


def prepare(config_files, repository_root, capsys, tmp_path):
    settings, docs, _ = config_files
    assert (
        main(
            [
                "collect",
                "--config",
                str(settings),
                "--fixture",
                str(repository_root / "tests/fixtures/greenhouse/compensation.json"),
                "--persist",
            ]
        )
        == 0
    )
    capsys.readouterr()
    database = load_configuration(settings).settings.database_path
    job = list_jobs(database)[0]
    args = ["jobs", "compensation", "--config", str(settings), "--job-id", job["id"]]
    assert main([*args, "--template"]) == 0
    document = json.loads(capsys.readouterr().out)
    assert document["reviewed_by"] is None and document["employer_components"] is None
    description = job["payload"]["description"]

    def quote(text):
        start = description.index(text)
        return {
            "text": text,
            "evidence": {"field": "description", "start": start, "end": start + len(text)},
        }

    document.update(
        reviewed_by="synthetic-reviewer",
        reviewed_on="2026-11-29",
        employer_components=[
            {
                "id": "base",
                "kind": "base_salary",
                "unit": "money",
                "minimum": "5000.50",
                "maximum": "6000.75",
                "currency": "EUR",
                "period": "monthly",
                "tax_basis": "gross",
                "source": quote(
                    "Gross base salary: EUR 5000.50 to 6000.75 per month, paid 13 times per year."
                ),
                "payments_per_year": {"count": 13, "source": quote("paid 13 times per year")},
            },
            {
                "id": "signing",
                "kind": "signing_bonus",
                "unit": "money",
                "minimum": "3000",
                "maximum": "3000",
                "currency": "EUR",
                "period": "one_time",
                "source": quote("Signing bonus: EUR 3000 one time."),
            },
            {
                "id": "equity",
                "kind": "equity",
                "unit": "shares",
                "minimum": "100",
                "maximum": "100",
                "source": quote("Equity: 100 shares; vesting is unspecified."),
            },
        ],
    )
    path = tmp_path / "pay-review.yml"
    path.write_text(json.dumps(document), encoding="utf-8")
    return args, database, settings.parent / docs["settings"]["profile_file"], path, document


def test_compensation_cli_is_exact_read_only_and_keeps_one_time_equity_and_unknowns_separate(
    config_files, repository_root, capsys, tmp_path, monkeypatch
):
    args, database, profile, path, _ = prepare(config_files, repository_root, capsys, tmp_path)

    def forbidden(*args, **kwargs):
        raise AssertionError("Compensation review must not call a model")

    monkeypatch.setattr("career_intelligence.analysis.matching.proposals.OllamaProvider", forbidden)
    before = [item.read_bytes() for item in (database, profile, path)]
    reports = []
    for _ in range(2):
        assert main([*args, "--review", str(path)]) == 0
        output = capsys.readouterr()
        assert not output.err
        result = json.loads(output.out)
        base, signing, equity = result["employer_components"]
        assert (
            base["annual_amount"]["minimum"] == "65006.50"
            and base["annual_amount"]["maximum"] == "78009.75"
        )
        assert (
            base["annual_amount"]["tax_basis"] == "gross"
            and base["annual_amount"]["certainty"] is None
        )
        assert signing["annual_amount"] is None and equity["annual_amount"] is None
        assert result["benchmarks"] is None and result["estimates"] is None
        assert result["employer_disclosed_total_ids"] == [] and "total_compensation" not in result
        reports.append(result)
    assert (
        reports[0] == reports[1]
        and [item.read_bytes() for item in (database, profile, path)] == before
    )


@pytest.mark.parametrize(
    "failure",
    [
        "quote",
        "payment_quote",
        "stale",
        "unknown_kind",
        "duplicate",
        "unreviewed",
        "oversized",
        "unsafe",
    ],
)
def test_invalid_compensation_reviews_fail_wholly_with_safe_errors_and_no_writes(
    failure, config_files, repository_root, capsys, tmp_path
):
    args, database, profile, path, data = prepare(config_files, repository_root, capsys, tmp_path)
    if failure == "quote":
        data["employer_components"][2]["source"]["text"] = "PRIVATE_UNSUPPORTED"
    elif failure == "payment_quote":
        data["employer_components"][0]["payments_per_year"]["source"]["text"] = (
            "PRIVATE_UNSUPPORTED"
        )
    elif failure == "stale":
        data["revision"] = 99
    elif failure == "unknown_kind":
        data["employer_components"][0]["kind"] = "PRIVATE_UNSUPPORTED"
    elif failure == "unreviewed":
        data["reviewed_by"] = None
    path.write_text(json.dumps(data), encoding="utf-8")
    if failure == "duplicate":
        path.write_text("schema_version: 1\nschema_version: 1\n", encoding="utf-8")
    elif failure == "oversized":
        path.write_bytes(b"x" * 1_048_577)
    elif failure == "unsafe":
        path.write_text("!!python/object:PRIVATE_UNSUPPORTED {}", encoding="utf-8")
    before = [item.read_bytes() for item in (database, profile)]
    assert main([*args, "--review", str(path)]) == 2
    output = capsys.readouterr()
    assert not output.out and "PRIVATE_UNSUPPORTED" not in output.err
    assert json.loads(output.err)["event"] == "configuration_error"
    assert [item.read_bytes() for item in (database, profile)] == before


def test_historical_compensation_review_needs_explicit_revision_selection(
    config_files, repository_root, capsys, tmp_path
):
    args, _, _, path, _ = prepare(config_files, repository_root, capsys, tmp_path)
    source = json.loads(
        (repository_root / "tests/fixtures/greenhouse/compensation.json").read_text()
    )
    source["jobs"][0]["content"] += " Updated benefits."
    changed = tmp_path / "changed.json"
    changed.write_text(json.dumps(source), encoding="utf-8")
    assert main(["collect", "--config", args[3], "--fixture", str(changed), "--persist"]) == 0
    capsys.readouterr()
    assert main([*args, "--review", str(path)]) == 2
    capsys.readouterr()
    assert main([*args, "--review", str(path), "--revision", "1"]) == 0
    assert json.loads(capsys.readouterr().out)["revision"] == 1
