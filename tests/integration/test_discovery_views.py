"""One snapshot keeps unknowns separate from explicit matches and selected view counts."""

import json

import pytest

from career_intelligence.collection.models import CollectionPreview
from career_intelligence.persistence.sqlite import Store
from career_intelligence.shared.opportunities import OpportunityQuery, OpportunityReadError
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


def test_diagnostics_explain_strict_zero_without_discarding_unknowns(classified_workspace):
    _, loaded = classified_workspace
    page = opportunities(loaded, OpportunityQuery(decision="profile", order="discovery"))
    assert page.company_count == 1
    assert page.scope_reasons == {
        "role_uncertain": 1,
        "location_uncertain": 1,
        "seniority_excluded": 1,
    }
    assert page.total == 34 and all(item.decision == "keep" for item in page.items)
    query = OpportunityQuery(search="%_", decision="keep")
    empty = opportunities(loaded, query)
    assert empty.total == 0 and empty.scope_reasons == {
        "role_uncertain": 1,
        "location_uncertain": 1,
    }


def test_uncertain_role_location_pay_and_junior_label_are_not_hard_rejections(classified_workspace):
    config, _ = classified_workspace
    snapshot = read_snapshot(config)
    candidate = json.loads(snapshot.profile_json)
    candidate["preferences"].update(
        target_roles=["ML Engineer"], locations=["Elsewhere"], target_seniority=["Junior"]
    )
    saved = save_profile(
        preview_profile(snapshot, candidate, enabled=True), confirmed=True, enabled=True
    )
    refilter_snapshot(saved, enabled=True)
    strict = opportunities(saved.loaded, OpportunityQuery(decision="keep"))
    soft = opportunities(saved.loaded, OpportunityQuery(decision="profile", order="discovery"))
    assert strict.total == 0 and soft.total == 34
    assert soft.decisions == {"review": 34} and soft.scope_decisions["exclude"] == 1
    assert soft.scope_reasons["location_uncertain"] == 35


def test_discovery_order_prioritizes_title_signals_and_keeps_read_api_default(classified_workspace):
    config, _ = classified_workspace
    snapshot = read_snapshot(config)
    candidate = json.loads(snapshot.profile_json)
    candidate["preferences"]["locations"] = ["Elsewhere"]
    saved = save_profile(
        preview_profile(snapshot, candidate, enabled=True), confirmed=True, enabled=True
    )
    refilter_snapshot(saved, enabled=True)
    page = opportunities(
        saved.loaded, OpportunityQuery(decision="profile", order="discovery", page_size=50)
    )
    assert page.total == 34 and all(item.decision == "review" for item in page.items)
    assert all(
        any(reason.code == "role_match" for reason in item.reasons) for item in page.items[:-1]
    )
    assert any(reason.code == "role_uncertain" for reason in page.items[-1].reasons)
    assert OpportunityQuery().order == "recorded"


def test_lexical_overlap_helps_discovery_without_promoting_uncertain_matches(classified_workspace):
    config, _ = classified_workspace
    snapshot = read_snapshot(config)
    candidate = json.loads(snapshot.profile_json)
    candidate["preferences"].update(target_roles=["ML Engineer"], locations=["Elsewhere"])
    saved = save_profile(
        preview_profile(snapshot, candidate, enabled=True), confirmed=True, enabled=True
    )
    refilter_snapshot(saved, enabled=True)
    before = saved.loaded.settings.database_path.read_bytes()
    page = opportunities(
        saved.loaded, OpportunityQuery(decision="profile", order="discovery", page_size=50)
    )
    assert page.decisions == {"review": 34} and page.total == 34
    assert all(item.title_word_overlap is True for item in page.items[:-1])
    assert page.items[-1].title_word_overlap is False
    assert not any(reason.code == "role_match" for item in page.items for reason in item.reasons)
    assert all(
        item.title_word_overlap is None
        for item in opportunities(saved.loaded, OpportunityQuery()).items
    )
    assert saved.loaded.settings.database_path.read_bytes() == before


@pytest.mark.parametrize("roles", [["PRIVATE" * 3000], [f"term{index}" for index in range(129)]])
def test_discovery_term_bounds_fail_safely_without_changing_legacy_reads(
    classified_workspace, roles
):
    from dataclasses import replace

    _, loaded = classified_workspace
    profile = loaded.profile.model_copy(
        update={
            "preferences": loaded.profile.preferences.model_copy(update={"target_roles": roles})
        }
    )
    modified = replace(loaded, profile=profile)
    before = loaded.settings.database_path.read_bytes()
    with pytest.raises(OpportunityReadError) as caught:
        opportunities(modified, OpportunityQuery(order="discovery"))
    assert "PRIVATE" not in str(caught.value)
    assert opportunities(modified, OpportunityQuery()).total == 35
    assert loaded.settings.database_path.read_bytes() == before
