import json

import pytest

from career_intelligence.cli import main
from career_intelligence.config import load_configuration
from career_intelligence.persistence.sqlite import list_jobs


def prepare(config_files, repository_root, capsys, tmp_path):
    settings, docs, write = config_files
    docs["profile"]["preferences"]["compensation"]["fallback_annual_total"] = 90000
    profile = write("profile", docs["profile"])
    assert (
        main(
            [
                "collect",
                "--config",
                str(settings),
                "--fixture",
                str(repository_root / "tests/fixtures/greenhouse/compensation_total.json"),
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
    data = json.loads(capsys.readouterr().out)
    text = job["payload"]["description"]
    data.update(
        reviewed_by="synthetic-reviewer",
        reviewed_on="2026-11-29",
        employer_components=[
            {
                "id": "total",
                "kind": "total_compensation",
                "unit": "money",
                "currency": "EUR",
                "minimum": "90000",
                "maximum": "110000",
                "period": "annual",
                "tax_basis": "gross",
                "certainty": "target",
                "source": {
                    "text": text,
                    "evidence": {"field": "description", "start": 0, "end": len(text)},
                },
            }
        ],
    )
    review = tmp_path / "comparison-review.yml"
    review.write_text(json.dumps(data), encoding="utf-8")
    policy = tmp_path / "comparison-policy.yml"
    policy.write_bytes((repository_root / "conf/compensation-comparison.example.yml").read_bytes())
    return args, review, policy, database, profile, data


def test_cli_comparison_preserves_base_report_and_all_files_without_calling_a_model(
    config_files, repository_root, capsys, tmp_path, monkeypatch
):
    args, review, policy, database, profile, _ = prepare(
        config_files, repository_root, capsys, tmp_path
    )

    def forbidden(*args, **kwargs):
        raise AssertionError("Comparison must never call a model")

    monkeypatch.setattr("career_intelligence.analysis.matching.proposals.OllamaProvider", forbidden)
    before = [path.read_bytes() for path in (database, profile, review, policy)]
    assert main([*args, "--review", str(review)]) == 0
    original = json.loads(capsys.readouterr().out)
    reports = []
    for _ in range(2):
        assert main([*args, "--review", str(review), "--compare-policy", str(policy)]) == 0
        output = capsys.readouterr()
        assert not output.err
        result = json.loads(output.out)
        assert result["totals"][0]["target"]["status"] == "overlaps"
        assert result["totals"][0]["fallback"]["status"] == "meets"
        assert result["compensation_assessment"] == original
        reports.append(result)
    assert reports[0] == reports[1]
    assert [path.read_bytes() for path in (database, profile, review, policy)] == before


@pytest.mark.parametrize(
    "content",
    [
        "tax_basis: PRIVATE_VALUE",
        "schema_version: 1\nschema_version: 1\n",
        "!!python/object:PRIVATE_VALUE {}",
        "x" * 1_048_577,
    ],
)
def test_invalid_comparison_policy_is_redacted_and_cannot_change_storage(
    content, config_files, repository_root, capsys, tmp_path
):
    args, review, policy, database, profile, _ = prepare(
        config_files, repository_root, capsys, tmp_path
    )
    policy.write_text(content, encoding="utf-8")
    before = [path.read_bytes() for path in (database, profile)]
    assert main([*args, "--review", str(review), "--compare-policy", str(policy)]) == 2
    output = capsys.readouterr()
    assert not output.out and "PRIVATE_VALUE" not in output.err
    assert json.loads(output.err)["event"] == "configuration_error"
    assert [path.read_bytes() for path in (database, profile)] == before


def test_mismatched_tax_basis_is_reported_without_excluding_the_job(
    config_files, repository_root, capsys, tmp_path
):
    args, review, policy, database, _, data = prepare(
        config_files, repository_root, capsys, tmp_path
    )
    data["employer_components"][0]["tax_basis"] = "net"
    review.write_text(json.dumps(data), encoding="utf-8")
    before = database.read_bytes()
    assert main([*args, "--review", str(review), "--compare-policy", str(policy)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["totals"][0]["target"]["status"] == "not_comparable"
    assert database.read_bytes() == before
    assert main(["jobs", "list", "--config", args[3]]) == 0
    assert json.loads(capsys.readouterr().out)["jobs"]


def test_profile_edits_change_comparison_binding_but_do_not_invalidate_source_pay_review(
    config_files, repository_root, capsys, tmp_path
):
    args, review, policy, database, _, _ = prepare(config_files, repository_root, capsys, tmp_path)
    assert main([*args, "--review", str(review), "--compare-policy", str(policy)]) == 0
    first = json.loads(capsys.readouterr().out)
    _, docs, write = config_files
    docs["profile"]["preferences"]["compensation"]["target_annual_total"] = 120000
    write("profile", docs["profile"])
    before = database.read_bytes()
    assert main([*args, "--review", str(review), "--compare-policy", str(policy)]) == 0
    second = json.loads(capsys.readouterr().out)
    assert second["totals"][0]["target"]["status"] == "below"
    assert second["profile_hash"] != first["profile_hash"]
    assert (
        second["compensation_assessment"]["assessment_hash"]
        == first["compensation_assessment"]["assessment_hash"]
    )
    assert database.read_bytes() == before


def test_comparison_policy_cannot_be_used_with_an_unreviewed_template(config_files, capsys):
    settings, _, _ = config_files
    with pytest.raises(SystemExit) as error:
        main(
            [
                "jobs",
                "compensation",
                "--config",
                str(settings),
                "--job-id",
                "unused",
                "--template",
                "--compare-policy",
                "unused",
            ]
        )
    assert error.value.code == 2
    assert "requires --review" in capsys.readouterr().err
