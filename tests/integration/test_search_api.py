"""Synthetic private-profile HTTP confirmation/CAS and separate refilter invariants."""

import json
from concurrent.futures import ThreadPoolExecutor

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from career_intelligence.api.app import create_app
from career_intelligence.api.contracts import SearchStart
from career_intelligence.api.search import SearchCommandError, SearchSession
from career_intelligence.config import load_configuration
from career_intelligence.persistence.sqlite import Store
from career_intelligence.workflows.profile import initialize_workspace

ORIGIN = "http://127.0.0.1:8765"
TOKEN = "synthetic-search-session-00000000000000000"
ROOT = "/api/v1/search/drafts"


@pytest.fixture
def search_client(dashboard_workspace, tmp_path):
    settings, loaded, _ = dashboard_workspace
    with Store(loaded.settings.database_path) as store:
        store.refilter(loaded.profile, loaded.settings.filters)
    config = initialize_workspace(settings, tmp_path / "search.local")
    app = create_app(
        lambda: load_configuration(config),
        session_token=TOKEN,
        profile_config=config,
        edit_profile=True,
    )
    client = TestClient(app, base_url=ORIGIN, client=("127.0.0.1", 1))
    response = client.post(
        "/api/v1/session", headers={"Origin": ORIGIN, "X-Career-Bootstrap": TOKEN}
    )
    client.headers.update({"Origin": ORIGIN, "X-Career-Context": response.json()["context_id"]})
    return client, config, load_configuration(config)


def start(client, message="Machine Learning Engineer in Berlin", **extra):
    response = client.post(ROOT, json={"message": message, **extra})
    assert response.status_code == 200, response.json()
    return response.json()


def preview(client, draft, proposed=None):
    response = client.post(
        f"{ROOT}/{draft['draft_id']}/preview",
        json={"revision": draft["revision"], "values": proposed or draft["values"]},
    )
    assert response.status_code == 200, response.json()
    return response.json()


def confirmation(draft):
    return {"revision": draft["revision"], "preview_id": draft["preview_id"], "confirmed": True}


def test_real_save_is_confirmed_and_refilter_is_a_separate_action(search_client):
    client, config, loaded = search_client
    db = loaded.settings.database_path
    original_db, original_profile = db.read_bytes(), loaded.profile.model_dump(mode="json")
    draft = start(client)
    assert draft["values"]["roles"] == ["Machine Learning Engineer"]
    assert draft["values"]["locations"] == ["Berlin"] and draft["question"] is None
    assert load_configuration(config).profile.model_dump(mode="json") == original_profile
    draft = preview(client, draft, {**draft["values"], "roles": ["Research Engineer"]})
    assert draft["current"]["roles"] != draft["values"]["roles"]
    assert db.read_bytes() == original_db
    response = client.post(f"{ROOT}/{draft['draft_id']}/confirm", json=confirmation(draft))
    assert response.status_code == 200
    saved = response.json()
    expected = json.loads(json.dumps(original_profile))
    expected["preferences"]["target_roles"] = ["Research Engineer"]
    expected["preferences"]["locations"] = ["Berlin"]
    assert load_configuration(config).profile.model_dump(mode="json") == expected
    assert db.read_bytes() == original_db
    assert client.get("/api/v1/opportunities").json()["scope_decisions"] == {"not_current": 35}
    # A repeated confirmed receipt must not replace the file a second time.
    stamp = loaded.settings.profile_file.stat().st_mtime_ns
    assert (
        client.post(f"{ROOT}/{draft['draft_id']}/confirm", json=confirmation(draft)).status_code
        == 200
    )
    assert loaded.settings.profile_file.stat().st_mtime_ns == stamp
    refilter = client.post(
        f"{ROOT}/{draft['draft_id']}/refilter", json={"revision": saved["revision"]}
    )
    assert refilter.status_code == 200 and refilter.json()["status"] == "refiltered"
    assert (
        "not_current"
        not in client.get("/api/v1/opportunities?decision=all").json()["scope_decisions"]
    )
    after = db.read_bytes()
    assert (
        client.post(
            f"{ROOT}/{draft['draft_id']}/refilter", json={"revision": saved["revision"]}
        ).status_code
        == 200
    )
    assert db.read_bytes() == after
    text = json.dumps(saved)
    for private in (
        str(config),
        str(db),
        "profile_sha",
        "profile_json",
        "context_sha",
        "compensation",
    ):
        assert private not in text


@pytest.mark.parametrize(
    "message",
    [
        "Je ne veux pas Research Engineer in Berlin",
        "Je suis Research Engineer",
        "Research Engineer if remote",
    ],
)
def test_unsupported_messages_leave_every_criterion_unchanged(search_client, message):
    client, _, loaded = search_client
    before = loaded.settings.profile_file.read_bytes()
    draft = start(client, message)
    assert draft["status"] == "blocked" and draft["values"] == draft["current"]
    assert loaded.settings.profile_file.read_bytes() == before


@pytest.mark.parametrize("confirmed", [False, 1, "true", None])
def test_confirmation_is_an_affirmative_boolean_only(search_client, confirmed):
    client, _, loaded = search_client
    before = loaded.settings.profile_file.read_bytes()
    draft = preview(client, start(client))
    request = {**confirmation(draft), "confirmed": confirmed}
    assert client.post(f"{ROOT}/{draft['draft_id']}/confirm", json=request).status_code == 422
    assert loaded.settings.profile_file.read_bytes() == before


def test_draft_no_preview_and_stale_preview_cannot_apply_or_refilter(search_client):
    client, _, loaded = search_client
    before = loaded.settings.profile_file.read_bytes()
    first = start(client)
    assert (
        client.post(
            f"{ROOT}/{first['draft_id']}/refilter", json={"revision": first["revision"]}
        ).status_code
        == 409
    )
    draft = preview(client, first)
    old = confirmation(draft)
    next_draft = client.post(
        f"{ROOT}/{draft['draft_id']}/message",
        json={"revision": draft["revision"], "message": "Research Engineer in Paris"},
    ).json()
    assert next_draft["preview_id"] is None
    assert client.post(f"{ROOT}/{draft['draft_id']}/confirm", json=old).status_code == 409
    assert loaded.settings.profile_file.read_bytes() == before


def test_competing_profile_config_and_watchlist_changes_invalidate_confirmation(search_client):
    client, _, loaded = search_client
    draft = preview(client, start(client))
    path = loaded.settings.companies_file
    path.write_bytes(path.read_bytes() + b"\n# cooperating context change\n")
    before = loaded.settings.profile_file.read_bytes()
    assert client.post(f"{ROOT}/{draft['draft_id']}/confirm", json=confirmation(draft)).json() == {
        "code": "profile_conflict"
    }
    assert loaded.settings.profile_file.read_bytes() == before


def test_two_drafts_cannot_silently_overwrite_each_other(search_client):
    client, config, _ = search_client
    one = preview(client, start(client))
    two = preview(client, start(client, "Research Engineer in Madrid"))
    assert (
        client.post(f"{ROOT}/{one['draft_id']}/confirm", json=confirmation(one)).status_code == 200
    )
    assert (
        client.post(f"{ROOT}/{two['draft_id']}/confirm", json=confirmation(two)).status_code == 409
    )
    assert load_configuration(config).profile.preferences.locations == ["Berlin"]


def test_origins_body_limits_and_extra_candidate_facts_are_rejected(search_client):
    client = search_client[0]
    assert client.post(ROOT, json={}, headers={"Origin": "https://evil.invalid"}).status_code == 403
    assert client.post(ROOT, json={"message": "x" * 70000}).status_code in {400, 413}
    assert (
        client.post(ROOT, json={"message": "Research Engineer", "skills": ["invented"]}).status_code
        == 422
    )
    assert (
        client.post(ROOT, content="{}", headers={"Content-Type": "text/plain"}).status_code == 400
    )
    assert (
        client.post(
            ROOT,
            content="{}",
            headers={"Transfer-Encoding": "chunked", "Content-Type": "application/json"},
        ).status_code
        == 400
    )


def test_expiry_capacity_turn_bound_and_optional_questions(search_client):
    client, config, _ = search_client
    now = [0.0]
    session = SearchSession(config, enabled=True, clock=lambda: now[0])
    draft = session.start(SearchStart(message="Machine Learning Engineer", questions=True))
    assert draft.question == "location"
    for _ in range(7):
        session.start(SearchStart())
    with pytest.raises(SearchCommandError):
        session.start(SearchStart())
    now[0] = 1801
    with pytest.raises(SearchCommandError):
        session.get(draft.draft_id)
    fresh = session.start(SearchStart())
    assert fresh.status == "draft"
    data = start(client)
    for _ in range(5):
        response = client.post(
            f"{ROOT}/{data['draft_id']}/message",
            json={"revision": data["revision"], "message": "Research Engineer"},
        )
        assert response.status_code == 200
        data = response.json()
    assert data["turns"] == 6
    assert (
        client.post(
            f"{ROOT}/{data['draft_id']}/message",
            json={"revision": data["revision"], "message": "Research Engineer"},
        ).status_code
        == 422
    )


def test_read_only_default_and_no_cross_launch_handle_recovery(search_client):
    editor, config, loaded = search_client
    draft = start(editor)
    app = create_app(lambda: loaded, session_token=TOKEN)
    client = TestClient(app, base_url=ORIGIN, client=("127.0.0.1", 1))
    response = client.post(
        "/api/v1/session", headers={"Origin": ORIGIN, "X-Career-Bootstrap": TOKEN}
    )
    client.headers.update({"Origin": ORIGIN, "X-Career-Context": response.json()["context_id"]})
    assert client.post(ROOT, json={}).json() == {"code": "editing_disabled"}
    with pytest.raises(SearchCommandError, match="proposal_expired"):
        SearchSession(config, enabled=True).get(draft["draft_id"])


def test_actual_body_limit_ignores_a_forged_smaller_content_length(search_client):
    client, _, loaded = search_client
    before = loaded.settings.profile_file.read_bytes()
    response = client.post(
        ROOT,
        content=b'{"message":"' + b"x" * 100000 + b'"}',
        headers={"Content-Type": "application/json", "Content-Length": "2"},
    )
    assert response.status_code in {400, 413}
    assert response.json()["code"] == "invalid_request"
    assert loaded.settings.profile_file.read_bytes() == before
    assert client.post(ROOT, json={}, headers={"Origin": ""}).status_code == 403


def test_simultaneous_confirmation_has_one_effect(search_client, monkeypatch):
    from career_intelligence.api import search

    client = search_client[0]
    draft = preview(client, start(client))
    original, writes = search.save_profile, []

    def counted(*args, **kwargs):
        writes.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(search, "save_profile", counted)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(
            pool.map(
                lambda _: client.post(
                    f"{ROOT}/{draft['draft_id']}/confirm", json=confirmation(draft)
                ),
                range(2),
            )
        )
    assert [response.status_code for response in results] == [200, 200]
    assert writes == [1]


@pytest.mark.parametrize("action", ["save", "refilter"])
def test_unknown_outcome_consumes_command_without_automatic_retry(
    search_client, monkeypatch, action
):
    from career_intelligence.api import search

    client = search_client[0]
    draft = preview(client, start(client))
    attempts = []

    def uncertain(*_args, **_kwargs):
        attempts.append(1)
        raise search.ProfileEditError("save_state_unknown")

    if action == "save":
        monkeypatch.setattr(search, "save_profile", uncertain)
        path, payload, code = "confirm", confirmation(draft), "action_uncertain"
    else:
        draft = client.post(f"{ROOT}/{draft['draft_id']}/confirm", json=confirmation(draft)).json()
        monkeypatch.setattr(search, "refilter_snapshot", uncertain)
        path, payload, code = "refilter", {"revision": draft["revision"]}, "refilter_failed"
    endpoint = f"{ROOT}/{draft['draft_id']}/{path}"
    assert client.post(endpoint, json=payload).json() == {"code": code}
    assert client.post(endpoint, json=payload).status_code == 409
    assert attempts == [1]
