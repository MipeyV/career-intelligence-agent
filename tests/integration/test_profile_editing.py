"""Synthetic private file edits, conflicts, rollback and explicit filtering invariants."""

import json
import sqlite3
from dataclasses import replace

import pytest

from career_intelligence.config import load_configuration, profile_hash
from career_intelligence.persistence import profile as files
from career_intelligence.shared.opportunities import OpportunityQuery
from career_intelligence.workflows.opportunities import opportunities
from career_intelligence.workflows.profile import (
    ProfileEditError,
    initialize_workspace,
    preview_profile,
    read_snapshot,
    refilter_snapshot,
    save_profile,
)


@pytest.fixture
def private_workspace(dashboard_workspace, tmp_path):
    settings, loaded, _ = dashboard_workspace
    private = initialize_workspace(settings, tmp_path / "personal.local")
    return private, loaded


def draft(snapshot):
    result = json.loads(snapshot.profile_json)
    result["preferences"]["target_roles"] = ["Research Engineer"]
    result["preferences"]["availability"] = "2027-07"
    return result


def table_rows(path):
    with sqlite3.connect(path) as con:
        names = [row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        return {
            name: sorted(con.execute('SELECT * FROM "' + name + '"').fetchall(), key=repr)
            for name in names
            if name != "filter_decisions"
        }


def test_preview_is_read_only_confirmed_save_survives_restart_and_stales_filters(private_workspace):
    path, original = private_workspace
    snap = read_snapshot(path)
    database = original.settings.database_path
    before = database.read_bytes()
    profile_before = snap.profile_path.read_bytes()
    preview = preview_profile(snap, draft(snap), enabled=True)
    assert preview.changed_sections == ("preferences",)
    assert snap.profile_path.read_bytes() == profile_before and database.read_bytes() == before
    with pytest.raises(ProfileEditError, match="confirmation_required"):
        save_profile(preview, confirmed=False, enabled=True)
    saved = save_profile(preview, confirmed=True, enabled=True)
    restarted = load_configuration(path)
    assert restarted.profile.preferences.availability == "2027-07"
    assert profile_hash(restarted.profile) != profile_hash(original.profile)
    assert opportunities(restarted, OpportunityQuery()).decisions == {"not_current": 35}
    assert database.read_bytes() == before
    assert "2027-07" not in repr(saved) and "Research Engineer" not in repr(preview)


@pytest.mark.parametrize("which", ["profile", "settings", "watchlist"])
def test_stale_preview_never_overwrites_current_files(private_workspace, which):
    path, _ = private_workspace
    snap = read_snapshot(path)
    preview = preview_profile(snap, draft(snap), enabled=True)
    target = {
        "profile": snap.profile_path,
        "settings": path,
        "watchlist": snap.loaded.settings.companies_file,
    }[which]
    target.write_bytes(target.read_bytes() + b"\n# external edit\n")
    before = snap.profile_path.read_bytes()
    with pytest.raises(ProfileEditError, match="conflict"):
        save_profile(preview, confirmed=True, enabled=True)
    assert snap.profile_path.read_bytes() == before


@pytest.mark.parametrize("mode", ["empty_roles", "date", "completion", "ongoing", "salary"])
def test_invalid_profile_preserves_file_and_database(private_workspace, mode):
    path, loaded = private_workspace
    snap = read_snapshot(path)
    candidate = draft(snap)
    if mode == "empty_roles":
        candidate["preferences"]["target_roles"] = []
    elif mode == "date":
        candidate["preferences"]["availability"] = "PRIVATE_INVALID_DATE"
    elif mode == "completion":
        candidate["education"] = [dict(institution="Synthetic", degree="MSc", completed=True)]
    elif mode == "ongoing":
        candidate["experience"] = [
            dict(
                employer="Synthetic", role="Engineer", start="2026", kind="employment", ongoing=True
            )
        ]
    else:
        candidate["preferences"]["compensation"]["fallback_annual_total"] = 999999999
    before = (snap.profile_path.read_bytes(), loaded.settings.database_path.read_bytes())
    with pytest.raises(ProfileEditError) as caught:
        preview_profile(snap, candidate, enabled=True)
    assert str(caught.value) == "invalid_profile"
    assert before == (snap.profile_path.read_bytes(), loaded.settings.database_path.read_bytes())
    assert not list(path.parent.glob("*.profile.lock"))


def test_disabled_and_protected_profiles_cannot_be_written(config_files, private_workspace):
    path = private_workspace[0]
    snap = read_snapshot(path)
    with pytest.raises(ProfileEditError, match="editing_disabled"):
        preview_profile(snap, draft(snap), enabled=False)
    source = read_snapshot(config_files[0])
    with pytest.raises(ProfileEditError, match="protected_profile"):
        preview_profile(source, draft(source), enabled=True)


def test_atomic_replace_failure_preserves_profile(private_workspace, monkeypatch):
    snap = read_snapshot(private_workspace[0])
    preview = preview_profile(snap, draft(snap), enabled=True)
    before = snap.profile_path.read_bytes()

    def fail(*args):
        raise OSError("PRIVATE_STORAGE")

    monkeypatch.setattr(files.os, "replace", fail)
    with pytest.raises(ProfileEditError, match="write_failed"):
        save_profile(preview, confirmed=True, enabled=True)
    assert snap.profile_path.read_bytes() == before
    assert not list(snap.profile_path.parent.glob(".profile-*.tmp"))


def test_two_previews_conflict_and_other_workspace_is_unchanged(private_workspace, tmp_path):
    path, _ = private_workspace
    second = initialize_workspace(path, tmp_path / "other.local")
    other = read_snapshot(second)
    other_bytes = other.profile_path.read_bytes()
    snap = read_snapshot(path)
    first = preview_profile(snap, draft(snap), enabled=True)
    changed = draft(snap)
    changed["preferences"]["availability"] = "2027"
    later = preview_profile(snap, changed, enabled=True)
    save_profile(first, confirmed=True, enabled=True)
    with pytest.raises(ProfileEditError, match="conflict"):
        save_profile(later, confirmed=True, enabled=True)
    assert other.profile_path.read_bytes() == other_bytes


def test_explicit_refilter_preserves_source_budgets_and_running_collections(private_workspace):
    path, loaded = private_workspace
    snap = read_snapshot(path)
    with sqlite3.connect(loaded.settings.database_path) as con:
        con.execute("UPDATE collection_runs SET status='running'")
        con.execute("INSERT INTO inference_windows VALUES ('synthetic','sha',1,128)")
    before = table_rows(loaded.settings.database_path)
    saved = save_profile(
        preview_profile(snap, draft(snap), enabled=True), confirmed=True, enabled=True
    )
    assert refilter_snapshot(saved, enabled=True)["job_count"] == 35
    assert refilter_snapshot(saved, enabled=True)["job_count"] == 35
    assert table_rows(loaded.settings.database_path) == before
    assert "not_current" not in opportunities(saved.loaded, OpportunityQuery()).decisions


@pytest.mark.parametrize("version", [3, 4, 5, 6])
def test_refilter_refuses_legacy_schema_without_migration(private_workspace, version):
    path, loaded = private_workspace
    with sqlite3.connect(loaded.settings.database_path) as con:
        con.execute("UPDATE schema_version SET version=?", (version,))
    before = loaded.settings.database_path.read_bytes()
    with pytest.raises(ProfileEditError, match="refilter_failed"):
        refilter_snapshot(read_snapshot(path), enabled=True)
    assert loaded.settings.database_path.read_bytes() == before


def test_restore_profile_through_review_preserves_null_empty_and_precision(private_workspace):
    path, _ = private_workspace
    snap = read_snapshot(path)
    original = json.loads(snap.profile_json)
    candidate = draft(snap)
    candidate.update(skills=[], languages=None)
    saved = save_profile(
        preview_profile(snap, candidate, enabled=True), confirmed=True, enabled=True
    )
    assert saved.loaded.profile.skills == [] and saved.loaded.profile.languages is None
    assert saved.loaded.profile.preferences.availability == "2027-07"
    restored = save_profile(
        preview_profile(saved, original, enabled=True), confirmed=True, enabled=True
    )
    assert restored.profile_json == snap.profile_json


def test_initialization_never_overwrites_existing_directory(config_files, tmp_path):
    target = tmp_path / "existing.local"
    target.mkdir()
    (target / "keep").write_text("synthetic")
    with pytest.raises(ProfileEditError, match="invalid_destination"):
        initialize_workspace(config_files[0], target)
    assert (target / "keep").read_text() == "synthetic"


def test_busy_profile_lock_never_changes_file(private_workspace):
    snap = read_snapshot(private_workspace[0])
    preview = preview_profile(snap, draft(snap), enabled=True)
    before = snap.profile_path.read_bytes()
    with files.profile_lock(snap):
        with pytest.raises(ProfileEditError, match="locked"):
            save_profile(preview, confirmed=True, enabled=True)
    assert snap.profile_path.read_bytes() == before


def test_refilter_failure_rolls_back_partial_filter_writes(private_workspace, monkeypatch):
    from career_intelligence.persistence import sqlite as storage

    path, loaded = private_workspace
    actual = storage.evaluate
    calls = []

    def fail_on_second(*args):
        calls.append(1)
        if len(calls) == 2:
            raise ValueError("PRIVATE_FAILURE")
        return actual(*args)

    monkeypatch.setattr(storage, "evaluate", fail_on_second)
    before = table_rows(loaded.settings.database_path)
    with pytest.raises(ProfileEditError, match="refilter_failed"):
        refilter_snapshot(read_snapshot(path), enabled=True)
    with sqlite3.connect(loaded.settings.database_path) as con:
        assert con.execute("SELECT COUNT(*) FROM filter_decisions").fetchone()[0] == 0
    assert table_rows(loaded.settings.database_path) == before


def test_mixed_multiline_evidence_is_not_split_or_promoted(private_workspace):
    path, _ = private_workspace
    snap = read_snapshot(path)
    candidate = draft(snap)
    candidate["skills"] = [dict(name="Python", evidence=["Synthetic project\nDetailed reference"])]
    saved = save_profile(
        preview_profile(snap, candidate, enabled=True), confirmed=True, enabled=True
    )
    assert saved.loaded.profile.skills[0].evidence == ["Synthetic project\nDetailed reference"]


def test_preview_tampering_is_rejected(private_workspace):
    snap = read_snapshot(private_workspace[0])
    preview = preview_profile(snap, draft(snap), enabled=True)
    before = snap.profile_path.read_bytes()
    bad = replace(preview, candidate_json=b"{}")
    with pytest.raises(ProfileEditError, match="invalid_preview"):
        save_profile(bad, confirmed=True, enabled=True)
    assert snap.profile_path.read_bytes() == before
