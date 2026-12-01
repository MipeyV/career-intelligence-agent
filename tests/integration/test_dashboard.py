"""Actual optional Streamlit AppTest, offline synthetic SQLite only."""

import sqlite3
from pathlib import Path

import pytest

pytest.importorskip("streamlit", reason="Optional dashboard extra is not installed")
from streamlit.testing.v1 import AppTest

from career_intelligence.persistence.sqlite import Store
from career_intelligence.shared.html import description_text

APP = Path(__file__).resolve().parents[2] / "src/career_intelligence/ui/dashboard.py"


def test_app_search_pagination_detail_and_rerun_are_read_only(dashboard_workspace, monkeypatch):
    settings, loaded, _ = dashboard_workspace
    monkeypatch.setenv("CAREER_DASHBOARD_CONFIG", str(settings))
    path = loaded.settings.database_path
    before = path.read_bytes()

    def forbidden(*args, **kwargs):
        raise AssertionError("No writer or provider in the browser")

    monkeypatch.setattr(Store, "__enter__", forbidden)
    app = AppTest.from_file(str(APP)).run(timeout=15)
    app.sidebar.radio(key="navigation").set_value("opportunities").run()
    app.radio(key="opportunity_view").set_value("all").run()
    assert not app.exception and not app.error
    assert app.metric[0].value == "35" and len(app.radio(key="selected_offer").options) == 20
    app.sidebar.number_input[0].set_value(2).run()
    assert not app.exception and app.metric[0].value == "35"
    assert len(app.radio(key="selected_offer").options) == 15
    app.text_input(key="opportunity_search").input("%_").run()
    assert app.sidebar.number_input[0].value == 1
    assert not app.exception and app.metric[0].value == "1"
    assert any("<script>" in element.value for element in app.text)
    assert "PRIVATE_RAW" not in str(app)
    app.text_input(key="opportunity_search").input("missing literal").run()
    assert app.metric[0].value == "0" and app.info
    assert path.read_bytes() == before
    restarted = AppTest.from_file(str(APP)).run(timeout=15)
    restarted.sidebar.radio(key="navigation").set_value("opportunities").run()
    restarted.radio(key="opportunity_view").set_value("all").run()
    assert restarted.metric[0].value == "35" and path.read_bytes() == before


def test_app_stale_filter_and_missing_configuration(dashboard_workspace, monkeypatch):
    settings, loaded, _ = dashboard_workspace
    monkeypatch.setenv("CAREER_DASHBOARD_CONFIG", str(settings))
    app = AppTest.from_file(str(APP)).run(timeout=15)
    app.sidebar.radio(key="navigation").set_value("opportunities").run()
    app.radio(key="opportunity_view").set_value("all").run()
    assert any("Aucun filtrage actuel" in value.value for value in app.info)
    monkeypatch.setenv("CAREER_DASHBOARD_CONFIG", str(settings.with_name("PRIVATE_MISSING.yml")))
    app.run()
    assert not app.exception and app.error and "PRIVATE_MISSING" not in app.error[0].value
    monkeypatch.delenv("CAREER_DASHBOARD_CONFIG")
    app.run()
    assert app.error and not app.exception


def test_app_source_formatting_is_safe_and_original_is_available(dashboard_workspace, monkeypatch):
    settings, loaded, _ = dashboard_workspace
    markup = (
        "<h2>Requirements</h2><ul><li><strong>Python</strong> required.</li></ul>"
        "<p>![bad](https://evil.invalid/img)</p><script>PRIVATE_SCRIPT</script>"
    )
    canonical = description_text(markup)
    with sqlite3.connect(loaded.settings.database_path) as con:
        con.execute(
            "UPDATE job_revisions SET payload=json_set(payload,'$.description',?), "
            "raw_record=json_set(raw_record,'$.content',?)",
            (canonical, markup),
        )
    before = loaded.settings.database_path.read_bytes()
    monkeypatch.setenv("CAREER_DASHBOARD_CONFIG", str(settings))
    app = AppTest.from_file(str(APP)).run(timeout=15)
    app.sidebar.radio(key="navigation").set_value("opportunities").run()
    app.radio(key="opportunity_view").set_value("all").run()
    assert not app.exception and not app.error
    assert any(value.value.startswith("- **Python**") for value in app.markdown)
    assert all(not value.proto.allow_html for value in app.markdown)
    assert any(value.value == canonical for value in app.text)
    assert "PRIVATE_SCRIPT" not in str(app)
    app.text_input(key="opportunity_search").input("engineer research").run()
    assert app.metric[0].value == "34"
    app.sidebar.selectbox(key="opportunity_search_mode").select("phrase").run()
    assert app.metric[0].value == "0"
    assert loaded.settings.database_path.read_bytes() == before
