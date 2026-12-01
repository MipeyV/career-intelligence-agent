"""One snapshot keeps unknowns separate from explicit matches and selected view counts."""

import json

import pytest

from career_intelligence.collection.models import CollectionPreview
from career_intelligence.persistence.sqlite import Store
from career_intelligence.shared.opportunities import OpportunityQuery
from career_intelligence.workflows.opportunities import opportunities
from career_intelligence.workflows.profile import (
    initialize_workspace,
    preview_profile,
    read_snapshot,
    refilter_snapshot,
    save_profile,
)


@pytest.fixture
def classified_workspace(dashboard_workspace, tmp_path):
    settings, loaded, source = dashboard_workspace
    postings = list(source.records)
    postings[1] = postings[1].model_copy(update={"title": "Senior Research Engineer"})
    with Store(loaded.settings.database_path) as store:
        store.ingest(
            CollectionPreview(
                mode="fixture", snapshots=[source.model_copy(update={"records": postings})]
            )
        )
    config = initialize_workspace(settings, tmp_path / "classified.local")
    settings_data = json.loads(config.read_text(encoding="utf-8"))
    settings_data["filters"]["excluded_title_seniority"] = ["Senior"]
    config.write_text(json.dumps(settings_data), encoding="utf-8")
    snapshot = read_snapshot(config)
    candidate = json.loads(snapshot.profile_json)
    candidate["preferences"]["target_roles"] = ["Research Engineer"]
    candidate["preferences"]["locations"] = ["Paris"]
    saved = save_profile(
        preview_profile(snapshot, candidate, enabled=True), confirmed=True, enabled=True
    )
    refilter_snapshot(saved, enabled=True)
    return config, saved.loaded


@pytest.mark.parametrize(
    "view,total",
    [
        (None, 35),
        ("profile", 34),
        ("keep", 33),
        ("review", 1),
        ("exclude", 1),
        ("not_current", 0),
    ],
)
def test_selected_view_preserves_all_scope_counts(classified_workspace, view, total):
    loaded = classified_workspace[1]
    before = loaded.settings.database_path.read_bytes()
    page = opportunities(loaded, OpportunityQuery(decision=view, page_size=1))
    assert page.total == total
    assert page.scope_decisions == {"keep": 33, "review": 1, "exclude": 1}
    if view == "profile":
        assert set(page.decisions) == {"keep", "review"}
    assert loaded.settings.database_path.read_bytes() == before


def test_counts_follow_search_company_and_availability_without_hiding_uncertainty(
    classified_workspace,
):
    loaded = classified_workspace[1]
    query = OpportunityQuery(
        search="senior", company="Example Company", availability="listed", decision="profile"
    )
    page = opportunities(loaded, query)
    assert page.total == 0 and page.scope_decisions == {"exclude": 1}
    page = opportunities(loaded, OpportunityQuery(search="%_", decision="review"))
    assert page.total == 1 and page.scope_decisions == {"review": 1}
    assert page.items[0].reasons


def test_stale_profile_never_appears_as_a_match(classified_workspace):
    config, _ = classified_workspace
    snapshot = read_snapshot(config)
    candidate = json.loads(snapshot.profile_json)
    candidate["preferences"]["availability"] = "2027-09"
    saved = save_profile(
        preview_profile(snapshot, candidate, enabled=True), confirmed=True, enabled=True
    )
    page = opportunities(saved.loaded, OpportunityQuery(decision="profile"))
    assert page.total == 0 and page.scope_decisions == {"not_current": 35}
    assert opportunities(saved.loaded, OpportunityQuery(decision="not_current")).total == 35
