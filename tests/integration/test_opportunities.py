"""Read-only full-scope pagination, conservative presence and binding invariants."""

import json
import sqlite3
from dataclasses import replace
from datetime import timedelta

import pytest
from pydantic import ValidationError

from career_intelligence.collection.models import CollectionPreview
from career_intelligence.persistence.sqlite import Store
from career_intelligence.shared.html import description_text
from career_intelligence.shared.opportunities import OpportunityQuery, OpportunityReadError
from career_intelligence.workflows.opportunities import application_link, opportunities


def test_full_scope_counts_pagination_selection_and_read_only_bytes(dashboard_workspace):
    _, loaded, _ = dashboard_workspace
    path = loaded.settings.database_path
    before = path.read_bytes()
    first = opportunities(loaded, OpportunityQuery(page_size=1))
    second = opportunities(loaded, OpportunityQuery(page_size=1, page=2))
    assert first.total == second.total == 35 and len(first.items) == len(second.items) == 1
    assert first.items[0].job_id != second.items[0].job_id
    assert first.decisions == {"not_current": 35} and first.availability == {"listed": 35}
    assert first.sources[0].status == "complete" and first.source_count == 1
    assert first.sources[0].last_complete_at == "2026-01-01T00:00:00Z"
    detail = opportunities(loaded, OpportunityQuery(selected_id=first.items[0].job_id))
    assert detail.selected == first.items[0]
    assert "PRIVATE_RAW" not in detail.model_dump_json()
    assert opportunities(loaded, OpportunityQuery(page=500)).total == 35
    assert path.read_bytes() == before


@pytest.mark.parametrize(
    "search,total", [("ingénieur études", 1), ("%_", 1), ("' OR 1=1 --", 0), ("PARIS", 34)]
)
def test_literal_unicode_search_and_exact_company(dashboard_workspace, search, total):
    loaded = dashboard_workspace[1]
    result = opportunities(loaded, OpportunityQuery(search=search, company="EXAMPLE COMPANY"))
    assert result.total == total
    assert opportunities(loaded, OpportunityQuery(company="example")).total == 0


def test_current_filters_and_changed_profile_or_revision(dashboard_workspace):
    _, loaded, snapshot = dashboard_workspace
    with Store(loaded.settings.database_path) as store:
        store.refilter(loaded.profile, loaded.settings.filters)
    page = opportunities(loaded, OpportunityQuery())
    assert "not_current" not in page.decisions and page.items[0].reasons
    preference = loaded.profile.preferences.model_copy(update={"target_roles": ["Unrelated"]})
    modified = replace(
        loaded, profile=loaded.profile.model_copy(update={"preferences": preference})
    )
    assert opportunities(modified, OpportunityQuery()).decisions == {"not_current": 35}
    posts = list(snapshot.records)
    posts[0] = posts[0].model_copy(update={"description": "Changed public synthetic description"})
    later = snapshot.model_copy(
        update={
            "records": posts,
            "started_at": snapshot.started_at + timedelta(days=1),
            "completed_at": snapshot.completed_at + timedelta(days=1),
        }
    )
    posts[0] = posts[0].model_copy(update={"observed_at": later.completed_at})
    with Store(loaded.settings.database_path) as store:
        store.ingest(CollectionPreview(mode="fixture", snapshots=[later]))
    result = opportunities(loaded, OpportunityQuery(decision="not_current"))
    assert result.total == 1 and result.items[0].revision == 2


def test_failed_source_preserves_presence_and_last_complete(dashboard_workspace):
    _, loaded, snapshot = dashboard_workspace
    failed = snapshot.model_copy(
        update={
            "status": "failed",
            "records": [],
            "observed_total": None,
            "started_at": snapshot.started_at + timedelta(days=1),
            "completed_at": snapshot.completed_at + timedelta(days=1),
        }
    )
    with Store(loaded.settings.database_path) as store:
        store.ingest(CollectionPreview(mode="fixture", snapshots=[failed]))
    page = opportunities(loaded, OpportunityQuery())
    assert page.total == 35 and "removed_from_source" not in page.availability
    assert page.sources[0].status == "failed"
    assert page.sources[0].last_complete_at == "2026-01-01T00:00:00Z"


@pytest.mark.parametrize("schema", [3, 4, 5, 6, 7])
def test_legacy_read_does_not_migrate_or_recover(dashboard_workspace, schema):
    loaded = dashboard_workspace[1]
    path = loaded.settings.database_path
    with sqlite3.connect(path) as con:
        con.execute("UPDATE schema_version SET version=?", (schema,))
        con.execute("UPDATE collection_runs SET status='running'")
    before = path.read_bytes()
    assert opportunities(loaded, OpportunityQuery()).total == 35
    assert path.read_bytes() == before


def test_invalid_bound_filter_fails_safely(dashboard_workspace):
    loaded = dashboard_workspace[1]
    with Store(loaded.settings.database_path) as store:
        store.refilter(loaded.profile, loaded.settings.filters)
    with sqlite3.connect(loaded.settings.database_path) as con:
        con.execute("UPDATE filter_decisions SET details=?", (json.dumps({"PRIVATE": "SECRET"}),))
    with pytest.raises(OpportunityReadError) as caught:
        opportunities(loaded, OpportunityQuery())
    assert "PRIVATE" not in str(caught.value) and "SECRET" not in str(caught.value)


def test_missing_database_does_not_create_it(config_files):
    from career_intelligence.config import load_configuration

    loaded = load_configuration(config_files[0])
    with pytest.raises(OpportunityReadError):
        opportunities(loaded, OpportunityQuery())
    assert not loaded.settings.database_path.exists()


@pytest.mark.parametrize(
    "options",
    [{"page": 0}, {"page": True}, {"page_size": 51}, {"search": "x" * 121}, {"decision": "hired"}],
)
def test_query_bounds(options):
    with pytest.raises(ValidationError):
        OpportunityQuery(**options)


@pytest.mark.parametrize(
    "url",
    [
        "javascript:alert(1)",
        "data:text/html,test",
        "https://user:password@example.com",
        "https://example.com:99999",
        "https://example.com/\n",
        "https://example.com\\evil",
        None,
    ],
)
def test_unsafe_links_are_not_offered(url):
    assert application_link(url) is None


def test_preserves_identifying_link_query():
    url = "https://example.com/careers?gh_jid=123&department=ml"
    assert application_link(url) == url


@pytest.mark.parametrize(
    "other_state,expected",
    [(None, "uncertain"), ("listed", "listed"), ("removed_from_source", "removed_from_source")],
)
def test_multi_source_presence_is_not_a_job_rejection(dashboard_workspace, other_state, expected):
    loaded = dashboard_workspace[1]
    path = loaded.settings.database_path
    with sqlite3.connect(path) as con:
        con.execute("UPDATE source_presence SET state='removed_from_source'")
        alias = con.execute(
            "SELECT id,job_id,provider,scope,post_id,canonical_url,fingerprint,last_seen "
            "FROM source_postings LIMIT 1"
        ).fetchone()
        con.execute(
            "INSERT INTO source_postings VALUES (?,?,?,?,?,?,?,?)",
            (
                "other-alias",
                alias[1],
                alias[2],
                "other-scope",
                "other-post",
                alias[5],
                alias[6],
                alias[7],
            ),
        )
        if other_state:
            con.execute(
                "INSERT INTO source_presence VALUES (?,?,?,?,?,?)",
                ("other-alias", "other-source", other_state, 0, None, alias[7]),
            )
    result = opportunities(loaded, OpportunityQuery(selected_id=alias[1]))
    assert result.selected.availability == expected
    assert result.total == 35


def test_description_preview_does_not_change_source_or_invent_unknowns(dashboard_workspace):
    loaded = dashboard_workspace[1]
    with sqlite3.connect(loaded.settings.database_path) as con:
        con.execute(
            "UPDATE job_revisions SET payload=json_set(payload,'$.description',?)", ("x" * 100001,)
        )
    before = loaded.settings.database_path.read_bytes()
    item = opportunities(loaded, OpportunityQuery()).items[0]
    assert item.description_truncated and len(item.description) == 100000
    assert loaded.settings.database_path.read_bytes() == before


@pytest.mark.parametrize("value", [1, {}, []])
def test_invalid_description_types_fail_without_coercing_facts(dashboard_workspace, value):
    loaded = dashboard_workspace[1]
    with sqlite3.connect(loaded.settings.database_path) as con:
        con.execute(
            "UPDATE job_revisions SET payload=json_set(payload,'$.description',json(?))",
            (json.dumps(value),),
        )
    with pytest.raises(OpportunityReadError):
        opportunities(loaded, OpportunityQuery())


@pytest.mark.parametrize(
    "search,total", [("engineer research", 34), ("ingenieur etudes", 1), ("Paris Engineer", 34)]
)
def test_word_search_counts_and_pagination_are_consistent(dashboard_workspace, search, total):
    loaded = dashboard_workspace[1]
    before = loaded.settings.database_path.read_bytes()
    result = opportunities(
        loaded, OpportunityQuery(search=search, search_mode="words", page_size=1)
    )
    assert result.total == total and len(result.items) == 1
    assert sum(result.decisions.values()) == total
    assert loaded.settings.database_path.read_bytes() == before


@pytest.mark.parametrize("compatible", [True, False])
def test_formatting_is_revision_bound_and_never_exposes_raw_content(
    dashboard_workspace, compatible
):
    loaded = dashboard_workspace[1]
    markup = (
        "<h2>Requirements</h2><ul><li><b>Python</b> required.</li></ul>"
        "<script>PRIVATE_SCRIPT</script>"
    )
    canonical = description_text(markup) if compatible else "Other revision text"
    with sqlite3.connect(loaded.settings.database_path) as con:
        con.execute(
            "UPDATE job_revisions SET payload=json_set(payload,'$.description',?), "
            "raw_record=json_set(raw_record,'$.content',?)",
            (canonical, markup),
        )
    before = loaded.settings.database_path.read_bytes()
    page = opportunities(loaded, OpportunityQuery())
    assert all(
        item.description_view.origin == ("source_markup" if compatible else "plain_text")
        for item in page.items
    )
    assert all(item.source_html is None for item in page.items)
    assert "PRIVATE_" not in page.model_dump_json()
    assert loaded.settings.database_path.read_bytes() == before
