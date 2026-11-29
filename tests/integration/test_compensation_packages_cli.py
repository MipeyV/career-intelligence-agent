import json

import pytest

from career_intelligence.cli import main
from career_intelligence.config import load_configuration
from career_intelligence.persistence.sqlite import list_jobs


def prepare(config_files, repository_root, capsys, tmp_path):
    settings, _, _ = config_files
    fixture = repository_root / "tests/fixtures/greenhouse/compensation_packages.json"
    assert main(["collect", "--config", str(settings), "--fixture", str(fixture), "--persist"]) == 0
    capsys.readouterr()
    config = load_configuration(settings)
    job = list_jobs(config.settings.database_path)[0]
    args = ["jobs", "compensation", "--config", str(settings), "--job-id", job["id"]]
    assert main([*args, "--template"]) == 0
    compensation = json.loads(capsys.readouterr().out)
    text = job["payload"]["description"]
    quote = {"text": text, "evidence": {"field": "description", "start": 0, "end": len(text)}}
    compensation.update(
        reviewed_by="synthetic-reviewer",
        reviewed_on="2026-11-29",
        employer_components=[
            {
                "id": identifier,
                "kind": kind,
                "minimum": amount,
                "maximum": amount,
                "unit": "money",
                "currency": "EUR",
                "period": "annual",
                "tax_basis": "gross",
                "certainty": "guaranteed",
                "reference_date": "2026-11-29",
                "source": quote,
            }
            for identifier, kind, amount in [
                ("total-a", "total_compensation", "100000"),
                ("total-b", "total_compensation", "110000"),
                ("base", "base_salary", "80000"),
            ]
        ],
    )
    pay_file = tmp_path / "pay-review.yml"
    pay_file.write_text(json.dumps(compensation), encoding="utf-8")
    assert main([*args, "--review", str(pay_file), "--packages-template"]) == 0
    packages = json.loads(capsys.readouterr().out)
    assert packages["reviewed_by"] is packages["reviewed_on"] is None
    packages.update(
        reviewed_by="synthetic-package-reviewer",
        reviewed_on="2026-11-29",
        packages=[
            {
                "id": identifier,
                "label": f"Option {identifier.upper()}",
                "source": quote,
                "total": {"component_id": f"total-{identifier}", "source": quote},
                "members": [{"component_id": "base", "source": quote}],
            }
            for identifier in ("a", "b")
        ],
        alternatives=[{"id": "choice", "package_ids": ["a", "b"], "source": quote}],
    )
    package_file = tmp_path / "packages-review.yml"
    package_file.write_text(json.dumps(packages), encoding="utf-8")
    return args, pay_file, package_file, config, packages, fixture


def test_package_cli_is_deterministic_read_only_and_does_not_call_a_provider(
    config_files, repository_root, capsys, tmp_path, monkeypatch
):
    args, pay_file, package_file, config, _, _ = prepare(
        config_files, repository_root, capsys, tmp_path
    )

    def forbidden(*args, **kwargs):
        raise AssertionError("Package checks must never call a provider")

    monkeypatch.setattr("career_intelligence.cli.app.OllamaProvider", forbidden)
    files = (config.settings.database_path, config.settings.profile_file, pay_file, package_file)
    before = [path.read_bytes() for path in files]
    assert main([*args, "--review", str(pay_file)]) == 0
    source_only = json.loads(capsys.readouterr().out)
    reports = []
    for _ in range(2):
        assert main([*args, "--review", str(pay_file), "--packages-review", str(package_file)]) == 0
        output = capsys.readouterr()
        assert not output.err
        result = json.loads(output.out)
        assert result["compensation_assessment"] == source_only
        assert result["shared_member_ids"] == ["base"]
        reports.append(result)
    assert reports[0] == reports[1]
    assert [path.read_bytes() for path in files] == before
    _, documents, write = config_files
    documents["profile"]["preferences"]["compensation"]["target_annual_total"] = 120000
    write("profile", documents["profile"])
    assert main([*args, "--review", str(pay_file), "--packages-review", str(package_file)]) == 0
    assert json.loads(capsys.readouterr().out) == reports[0]


@pytest.mark.parametrize(
    "content",
    [
        "reviewed_by: PRIVATE_VALUE",
        "schema_version: 1\nschema_version: 1\n",
        "!!python/object:PRIVATE_VALUE {}",
        "value: &alias [1]\nother: *alias",
        "x" * 1_048_577,
    ],
)
def test_package_loading_is_bounded_safe_and_redacted(
    content, config_files, repository_root, capsys, tmp_path
):
    args, pay_file, package_file, config, _, _ = prepare(
        config_files, repository_root, capsys, tmp_path
    )
    before = config.settings.database_path.read_bytes()
    package_file.write_text(content, encoding="utf-8")
    assert main([*args, "--review", str(pay_file), "--packages-review", str(package_file)]) == 2
    output = capsys.readouterr()
    assert not output.out and "PRIVATE_VALUE" not in output.err and "Traceback" not in output.err
    assert json.loads(output.err)["event"] == "configuration_error"
    assert config.settings.database_path.read_bytes() == before


def test_latest_revision_invalidates_packages_and_historical_selection_is_explicit(
    config_files, repository_root, capsys, tmp_path
):
    args, pay_file, package_file, config, _, fixture = prepare(
        config_files, repository_root, capsys, tmp_path
    )
    changed = json.loads(fixture.read_text(encoding="utf-8"))
    changed["jobs"][0]["content"] += " Updated package wording."
    changed_file = tmp_path / "changed.json"
    changed_file.write_text(json.dumps(changed), encoding="utf-8")
    settings, _, _ = config_files
    assert (
        main(["collect", "--config", str(settings), "--fixture", str(changed_file), "--persist"])
        == 0
    )
    capsys.readouterr()
    before = config.settings.database_path.read_bytes()
    assert main([*args, "--review", str(pay_file), "--packages-review", str(package_file)]) == 2
    output = capsys.readouterr()
    assert not output.out and json.loads(output.err)["event"] == "configuration_error"
    assert (
        main(
            [
                *args,
                "--revision",
                "1",
                "--review",
                str(pay_file),
                "--packages-review",
                str(package_file),
            ]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out)["revision"] == 1
    assert config.settings.database_path.read_bytes() == before


def test_changed_compensation_and_unsupported_unused_members_reject_the_whole_output(
    config_files, repository_root, capsys, tmp_path
):
    args, pay_file, package_file, _, data, _ = prepare(
        config_files, repository_root, capsys, tmp_path
    )
    data["packages"][1]["members"][0]["source"]["text"] = "PRIVATE_UNSUPPORTED"
    package_file.write_text(json.dumps(data), encoding="utf-8")
    assert main([*args, "--review", str(pay_file), "--packages-review", str(package_file)]) == 2
    output = capsys.readouterr()
    assert not output.out and "PRIVATE_UNSUPPORTED" not in output.err
    source_review = json.loads(pay_file.read_text(encoding="utf-8"))
    source_review["reviewed_by"] = "different-reviewer"
    pay_file.write_text(json.dumps(source_review), encoding="utf-8")
    assert main([*args, "--review", str(pay_file), "--packages-review", str(package_file)]) == 2
    output = capsys.readouterr()
    assert not output.out and "does not match" in output.err


@pytest.mark.parametrize("option", ["--packages-template", "--packages-review"])
def test_package_options_require_review_and_cannot_combine_with_other_modes(option, capsys):
    args = ["jobs", "compensation", "--config", "missing.yml", "--job-id", "synthetic"]
    value = [] if option == "--packages-template" else ["missing-packages.yml"]
    with pytest.raises(SystemExit) as error:
        main([*args, "--template", option, *value])
    assert error.value.code == 2 and "requires --review" in capsys.readouterr().err
    with pytest.raises(SystemExit) as error:
        main(
            [
                *args,
                "--review",
                "missing-review.yml",
                option,
                *value,
                "--compare-policy",
                "missing-policy.yml",
            ]
        )
    assert error.value.code == 2
    assert "not allowed" in capsys.readouterr().err
