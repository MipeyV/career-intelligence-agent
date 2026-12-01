"""Actual optional editor widgets; synthetic private files, no real candidate data."""

from pathlib import Path

import pytest

pytest.importorskip("streamlit", reason="Optional dashboard extra is not installed")
from streamlit.testing.v1 import AppTest

from career_intelligence.workflows.profile import initialize_workspace, read_snapshot

APP = Path(__file__).resolve().parents[2] / "src/career_intelligence/ui/dashboard.py"


def button(app, label):
    return next(value for value in app.button if value.label == label)


def field(app, path):
    return next(value for value in [*app.text_area, *app.text_input] if value.key.endswith(path))


@pytest.fixture
def editor(dashboard_workspace, tmp_path, monkeypatch):
    settings, _, _ = dashboard_workspace
    private = initialize_workspace(settings, tmp_path / "editor.local")
    monkeypatch.setenv("CAREER_DASHBOARD_CONFIG", str(private))
    monkeypatch.setenv("CAREER_DASHBOARD_EDIT_PROFILE", "1")
    app = AppTest.from_file(str(APP)).run(timeout=20)
    app.sidebar.radio(key="navigation").set_value("profile").run(timeout=20)
    assert not app.exception and not app.error
    return app, private


def test_preview_confirmation_persistence_and_restart(editor):
    app, path = editor
    snap = read_snapshot(path)
    before = snap.profile_path.read_bytes()
    field(app, "preferences.availability").input("2027-07").run()
    assert snap.profile_path.read_bytes() == before
    button(app, "Prévisualiser les modifications").click().run()
    assert not app.exception and not app.error
    assert button(app, "Confirmer l'enregistrement").disabled
    app.checkbox[0].check().run()
    button(app, "Confirmer l'enregistrement").click().run()
    assert not app.exception and not app.error and app.success
    assert read_snapshot(path).loaded.profile.preferences.availability == "2027-07"
    restarted = AppTest.from_file(str(APP)).run(timeout=20)
    restarted.sidebar.radio(key="navigation").set_value("profile").run(timeout=20)
    assert field(restarted, "preferences.availability").value == "2027-07"


def test_draft_change_invalidates_review_and_invalid_input_does_not_save(editor):
    app, path = editor
    before = read_snapshot(path).profile_path.read_bytes()
    field(app, "preferences.availability").input("2027-07").run()
    button(app, "Prévisualiser les modifications").click().run()
    app.checkbox[0].check().run()
    field(app, "preferences.availability").input("PRIVATE_INVALID_DATE").run()
    assert not app.checkbox and not any(
        value.label == "Confirmer l'enregistrement" for value in app.button
    )
    button(app, "Prévisualiser les modifications").click().run()
    assert app.error and "PRIVATE_INVALID_DATE" not in app.error[0].value
    assert read_snapshot(path).profile_path.read_bytes() == before


def test_workspace_switch_clears_draft_and_null_empty_is_explicit(editor, tmp_path, monkeypatch):
    app, first = editor
    second = initialize_workspace(first, tmp_path / "second.local")
    field(app, "preferences.availability").input("2027-09").run()
    monkeypatch.setenv("CAREER_DASHBOARD_CONFIG", str(second))
    app.run(timeout=20)
    assert field(app, "preferences.availability").value == "2028-10"
    known = next(value for value in app.toggle if value.key and value.key.endswith("skills.known"))
    known.set_value(True).run()
    button(app, "Prévisualiser les modifications").click().run()
    app.checkbox[0].check().run()
    button(app, "Confirmer l'enregistrement").click().run()
    assert read_snapshot(second).loaded.profile.skills == []
    assert read_snapshot(first).loaded.profile.skills is None
    assert read_snapshot(second).loaded.profile.languages is None


def test_noop_does_not_rewrite_and_disabled_editor_does_not_write(editor, monkeypatch):
    app, path = editor
    before = read_snapshot(path).profile_path.read_bytes()
    button(app, "Prévisualiser les modifications").click().run()
    assert any("Aucune modification" in value.value for value in app.info)
    assert read_snapshot(path).profile_path.read_bytes() == before
    monkeypatch.setenv("CAREER_DASHBOARD_EDIT_PROFILE", "0")
    app.run()
    assert not app.text_area and app.info
    assert read_snapshot(path).profile_path.read_bytes() == before


def test_education_forecast_does_not_become_completion(editor):
    app, path = editor
    known = next(
        value for value in app.toggle if value.key and value.key.endswith("education.known")
    )
    known.set_value(True).run()
    next(
        value for value in app.button if value.key and value.key.endswith("education.add")
    ).click().run()
    field(app, "education.0.institution").input("Synthetic Institute").run()
    field(app, "education.0.degree").input("MSc").run()
    field(app, "education.0.expected_graduation").input("2027-06").run()
    button(app, "Prévisualiser les modifications").click().run()
    assert not app.exception and not app.error
    app.checkbox[0].check().run()
    button(app, "Confirmer l'enregistrement").click().run()
    education = read_snapshot(path).loaded.profile.education[0]
    assert education.expected_graduation == "2027-06"
    assert education.completed is None and education.completion_date is None


def test_confirm_then_apply_opens_real_filtered_results_without_using_unsaved_draft(editor):
    app, path = editor
    field(app, "preferences.target_roles.0").input("Research Engineer").run()
    button(app, "Prévisualiser les modifications").click().run()
    app.checkbox[0].check().run()
    button(app, "Confirmer l'enregistrement").click().run()
    # A later unconfirmed draft must never alter the profile used for the results action.
    field(app, "preferences.target_roles.0").input("Unknown unsaved role").run()
    button(app, "Afficher mes offres filtrées").click().run(timeout=20)
    assert not app.exception and not app.error
    assert app.sidebar.radio(key="navigation").value == "opportunities"
    assert app.radio(key="opportunity_view").value == "profile"
    assert app.metric[0].value == "35" and app.metric[2].value == "1"
    assert read_snapshot(path).loaded.profile.preferences.target_roles == ["Research Engineer"]
    app.radio(key="opportunity_view").set_value("review").run()
    assert app.metric[0].value == "1" and app.metric[1].value == "34"


def test_refresh_is_explicit_and_failure_keeps_profile_and_navigation(editor, monkeypatch):
    from career_intelligence.ui import profile as adapter
    from career_intelligence.workflows.profile import ProfileEditError

    app, path = editor
    snapshot = read_snapshot(path)
    before = (
        snapshot.profile_path.read_bytes(),
        snapshot.loaded.settings.database_path.read_bytes(),
    )
    assert len(app.tabs) == 7 and not app.expander

    def failed(*args, **kwargs):
        raise ProfileEditError("refilter_failed")

    monkeypatch.setattr(adapter, "refilter_snapshot", failed)
    button(app, "Afficher mes offres filtrées").click().run()
    assert not app.exception and app.error
    assert app.sidebar.radio(key="navigation").value == "profile"
    assert (
        snapshot.profile_path.read_bytes(),
        snapshot.loaded.settings.database_path.read_bytes(),
    ) == before


def test_offers_page_refresh_updates_stale_counts_only_on_click(editor):
    app, path = editor
    app.sidebar.radio(key="navigation").set_value("opportunities").run()
    database = read_snapshot(path).loaded.settings.database_path
    before = database.read_bytes()
    assert app.metric[0].value == "0" and app.metric[3].value == "35"
    app.run()
    assert database.read_bytes() == before
    button(app, "Actualiser mes résultats").click().run(timeout=20)
    assert not app.exception and not app.error and app.metric[3].value == "0"
    assert app.metric[2].value == "35"  # Different role stays uncertain, never an explicit match.
    app.radio(key="opportunity_view").set_value("review").run()
    assert app.metric[0].value == "35"
