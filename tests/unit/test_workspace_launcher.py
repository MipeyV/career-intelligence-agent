"""Guarded launch works without optional imports and overrides ambient exposure/tracing."""

import sys
from types import SimpleNamespace

import pytest

from career_intelligence.api import __main__ as launcher


def test_help_needs_neither_optional_framework_nor_config(capsys):
    with pytest.raises(SystemExit) as result:
        launcher.main(["--help"])
    assert result.value.code == 0
    assert "--config" in capsys.readouterr().out


@pytest.mark.parametrize("port", ["0", "80", "65536"])
def test_public_or_invalid_ports_are_not_accepted(port):
    with pytest.raises(SystemExit) as result:
        launcher.main(["--config", "not-read", "--assets", "not-read", "--port", port])
    assert result.value.code == 2


def test_invalid_config_error_does_not_echo_private_path(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(launcher.importlib.util, "find_spec", lambda _: object())
    assert launcher.main(["--config", str(tmp_path / "PRIVATE_PATH"), "--assets", "not-read"]) == 2
    assert "PRIVATE_PATH" not in capsys.readouterr().err


def test_fresh_sessions_and_loopback_settings_override_ambient_environment(
    monkeypatch, config_files, tmp_path, capsys
):
    config = config_files[0]
    assets = tmp_path / "frontend"
    assets.mkdir()
    (assets / "index.html").write_text("synthetic", encoding="utf-8")
    (assets / "assets").mkdir()
    created, launched = [], []

    def create(load, **kwargs):
        assert load().profile.preferences.target_roles
        created.append(kwargs)
        return "synthetic-app"

    monkeypatch.setattr(launcher.importlib.util, "find_spec", lambda _: object())
    monkeypatch.setitem(
        sys.modules, "career_intelligence.api.app", SimpleNamespace(create_app=create)
    )
    monkeypatch.setitem(
        sys.modules, "uvicorn", SimpleNamespace(run=lambda app, **kw: launched.append(kw))
    )
    monkeypatch.setenv("OTEL_SDK_DISABLED", "false")
    monkeypatch.setenv("OTEL_TRACES_EXPORTER", "otlp")
    monkeypatch.setenv("OTEL_METRICS_EXPORTER", "otlp")
    monkeypatch.setenv("OTEL_LOGS_EXPORTER", "otlp")
    for _ in range(2):
        assert launcher.main(["--config", str(config), "--assets", str(assets)]) == 0
    assert created[0]["session_token"] != created[1]["session_token"]
    output = capsys.readouterr()
    assert "#session=" in output.out
    assert "No offers catalog exists" in output.err and "settings.local.yml" in output.err
    assert not launcher.load_configuration(config).settings.database_path.exists()
    for options in launched:
        assert options["host"] == "127.0.0.1"
        assert options["proxy_headers"] is False and options["access_log"] is False
        assert options["ws"] == "none" and options["limit_concurrency"] == 20
    assert launcher.os.environ["OTEL_SDK_DISABLED"] == "true"
    assert launcher.os.environ["OTEL_TRACES_EXPORTER"] == "none"
