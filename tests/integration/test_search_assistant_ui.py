"""Synthetic local conversation, draft correction, consent and saved-profile application."""

import json
from pathlib import Path

import pytest

pytest.importorskip("streamlit", reason="Optional dashboard extra is not installed")
from streamlit.testing.v1 import AppTest

from career_intelligence.workflows.profile import initialize_workspace, read_snapshot

APP = Path(__file__).resolve().parents[2] / "src/career_intelligence/ui/dashboard.py"


def button(app, label):
    return next(value for value in app.button if value.label == label)


def selection(app, name):
    return next(value for value in app.multiselect if value.key.endswith("-" + name))


@pytest.fixture
def conversation(dashboard_workspace, tmp_path, monkeypatch):
    settings, _, _ = dashboard_workspace
    config = initialize_workspace(settings, tmp_path / "conversation.local")
    monkeypatch.setenv("CAREER_DASHBOARD_CONFIG", str(config))
    monkeypatch.setenv("CAREER_DASHBOARD_EDIT_PROFILE", "1")
    app = AppTest.from_file(str(APP)).run(timeout=20)
    assert not app.exception and not app.error
    assert not app.multiselect
    button(app, "Afficher les critères actuels").click().run()
    return app, config


def test_conversation_proposes_corrections_without_questions_or_writes(conversation):
    app, config = conversation
    snapshot = read_snapshot(config)
    before = (
        snapshot.profile_path.read_bytes(),
        snapshot.loaded.settings.database_path.read_bytes(),
    )
    assert not app.toggle(key="sa-questions").value
    app.chat_input[0].set_value("Je cherche Machine Learning Engineer à Paris").run(timeout=20)
    assert not app.exception and not app.error
    assert selection(app, "locations").value == ["Paris"]
    assert selection(app, "roles").value == ["Machine Learning Engineer"]
    assert len(app.chat_message) == 2
    assert not any("?" in value.value for value in app.chat_message[1].text)
    assert (
        snapshot.profile_path.read_bytes(),
        snapshot.loaded.settings.database_path.read_bytes(),
    ) == before


def test_optional_questions_and_negative_message_do_not_invert_criteria(conversation):
    app, _ = conversation
    original = selection(app, "roles").value
    app.chat_input[0].set_value("Pas de Machine Learning Engineer").run()
    assert selection(app, "roles").value == original
    app.toggle(key="sa-questions").set_value(True).run()
    app.chat_input[0].set_value("Bonjour").run()
    assert "?" in app.chat_message[-1].text[0].value
    assert not app.exception


def test_correct_preview_confirm_then_apply_preserves_all_other_facts(conversation):
    app, config = conversation
    original = json.loads(read_snapshot(config).profile_json)
    app.chat_input[0].set_value("Je cherche Machine Learning Engineer à Paris").run()
    selection(app, "roles").set_value(["Research Engineer"]).run()
    button(app, "Prévisualiser ces critères").click().run()
    assert not button(app, "Confirmer ces critères").disabled
    button(app, "Confirmer ces critères").click().run()
    assert not app.exception and not app.error and app.success
    saved = json.loads(read_snapshot(config).profile_json)
    assert saved["preferences"]["target_roles"] == ["Research Engineer"]
    assert saved["preferences"]["locations"] == ["Paris"]
    for field in (
        "education",
        "experience",
        "skills",
        "languages",
        "work_authorizations",
        "projects",
    ):
        assert saved[field] == original[field]
    assert saved["preferences"]["availability"] == original["preferences"]["availability"]
    button(app, "Actualiser et voir les offres").click().run(timeout=20)
    assert not app.exception and app.sidebar.radio(key="navigation").value == "opportunities"
    assert app.radio(key="opportunity_view").value == "profile" and app.metric[0].value == "35"
    assert app.metric[2].value == "1"


def test_edit_invalidates_confirmation_and_new_message_replaces_only_mentioned_fields(conversation):
    app, config = conversation
    before = read_snapshot(config).profile_path.read_bytes()
    app.chat_input[0].set_value("Machine Learning Engineer à Paris").run()
    button(app, "Prévisualiser ces critères").click().run()
    app.chat_input[0].set_value("Plutôt à Lyon").run()
    assert not any(value.label == "Confirmer ces critères" for value in app.button)
    assert selection(app, "locations").value == ["Lyon"]
    assert selection(app, "roles").value == ["Machine Learning Engineer"]
    assert read_snapshot(config).profile_path.read_bytes() == before


def test_workspace_switch_clears_conversation_and_draft(conversation, tmp_path, monkeypatch):
    app, config = conversation
    app.chat_input[0].set_value("Machine Learning Engineer à PRIVATE_CITY").run()
    other = initialize_workspace(config, tmp_path / "other-conversation.local")
    monkeypatch.setenv("CAREER_DASHBOARD_CONFIG", str(other))
    app.run()
    assert not app.chat_message and not app.exception
    assert "PRIVATE_CITY" not in str(app)
    button(app, "Afficher les critères actuels").click().run()
    assert selection(app, "locations").value == []


def test_history_is_bounded_and_new_conversation_does_not_change_profile(conversation):
    app, config = conversation
    before = read_snapshot(config).profile_path.read_bytes()
    for _ in range(6):
        app.chat_input[0].set_value("Bonjour").run()
    assert len(app.chat_message) == 12 and app.chat_input[0].disabled
    button(app, "Nouvelle conversation").click().run()
    assert not app.chat_message and not app.chat_input[0].disabled and not app.exception
    assert read_snapshot(config).profile_path.read_bytes() == before


def test_chat_text_is_literal_and_disabled_editor_cannot_confirm(conversation, monkeypatch):
    app, config = conversation
    before = read_snapshot(config).profile_path.read_bytes()
    app.chat_input[0].set_value("<script>PRIVATE</script> ![x](https://evil.invalid/x)").run()
    assert any("<script>" in value.value for value in app.text)
    assert not any("evil.invalid" in value.value for value in app.markdown)
    monkeypatch.setenv("CAREER_DASHBOARD_EDIT_PROFILE", "0")
    app.run()
    assert button(app, "Prévisualiser ces critères").disabled
    assert button(app, "Actualiser et voir les offres").disabled
    assert read_snapshot(config).profile_path.read_bytes() == before


def test_stale_conversation_cannot_overwrite_an_external_edit(conversation):
    app, config = conversation
    app.chat_input[0].set_value("Machine Learning Engineer à Paris").run()
    button(app, "Prévisualiser ces critères").click().run()
    path = read_snapshot(config).profile_path
    path.write_bytes(path.read_bytes() + b"\n")
    current = path.read_bytes()
    app.run()
    assert app.warning and not app.exception
    assert button(app, "Confirmer ces critères").disabled
    assert button(app, "Actualiser et voir les offres").disabled
    assert path.read_bytes() == current
