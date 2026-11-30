"""Launcher remains importable without the extra and freezes local server settings."""

import pytest

from career_intelligence.ui import __main__ as launcher


def test_missing_extra_fails_before_subprocess(config_files, monkeypatch, capsys):
    monkeypatch.setattr(launcher.importlib.util, "find_spec", lambda name: None)
    assert launcher.main(["--config", str(config_files[0])]) == 2
    assert "optional dashboard extra" in capsys.readouterr().err


def test_launcher_freezes_loopback_and_privacy_options(config_files, monkeypatch):
    monkeypatch.setattr(launcher.importlib.util, "find_spec", lambda name: object())
    monkeypatch.setenv("STREAMLIT_SERVER_ADDRESS", "0.0.0.0")
    monkeypatch.setenv("STREAMLIT_BROWSER_GATHER_USAGE_STATS", "true")
    captured = []
    monkeypatch.setattr(
        launcher.subprocess,
        "call",
        lambda command, **kwargs: captured.append((command, kwargs)) or 0,
    )
    assert launcher.main(["--config", str(config_files[0]), "--port", "8507"]) == 0
    command, kwargs = captured[0]
    assert "--server.address=127.0.0.1" in command
    assert "--server.port=8507" in command and "--browser.gatherUsageStats=false" in command
    assert "--server.enableAgentApi=false" in command
    assert "--server.fileWatcherType=none" in command
    assert "--client.showErrorDetails=none" in command
    assert "--client.showErrorLinks=false" in command
    assert kwargs["env"]["CAREER_DASHBOARD_CONFIG"] == str(config_files[0].resolve())


@pytest.mark.parametrize("port", ["1", "65536", "bad"])
def test_invalid_port_has_bounded_safe_diagnostic(port, capsys):
    with pytest.raises(SystemExit) as caught:
        launcher.main(["--config", "not-read.yml", "--port", port])
    assert caught.value.code == 2 and len(capsys.readouterr().err) < 1000
