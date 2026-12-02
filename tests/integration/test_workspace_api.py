"""Browser projection, local capability boundary and read-only state on synthetic fixtures."""

import json
from dataclasses import replace

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from career_intelligence.api.app import ROUTES, create_app
from career_intelligence.persistence.sqlite import Store
from career_intelligence.shared.opportunities import OpportunityQuery
from career_intelligence.workflows.opportunities import opportunities

ORIGIN = "http://127.0.0.1:8765"
TOKEN = "synthetic-session-only-000000000000000000"


@pytest.fixture
def browser(dashboard_workspace, tmp_path):
    _, loaded, _ = dashboard_workspace
    assets = tmp_path / "assets-build"
    assets.mkdir()
    (assets / "index.html").write_text("<h1>Synthetic shell</h1>", encoding="utf-8")
    (assets / "assets").mkdir()
    (assets / "assets/app-abc.js").write_text("void 0;", encoding="utf-8")
    app = create_app(lambda: loaded, session_token=TOKEN, assets=assets)
    client = TestClient(app, base_url=ORIGIN, client=("127.0.0.1", 1234))
    return client, loaded, app


def login(client):
    result = client.post("/api/v1/session", headers={"Origin": ORIGIN, "X-Career-Bootstrap": TOKEN})
    assert result.status_code == 200 and result.json()["ready"] is True
    client.headers["X-Career-Context"] = result.json()["context_id"]
    assert "HttpOnly" in result.headers["set-cookie"]
    assert "SameSite=strict" in result.headers["set-cookie"]


def test_cookie_switch_cannot_mix_old_browser_context_with_another_launch(browser):
    client, loaded, _ = browser
    login(client)
    original_context = client.headers["X-Career-Context"]
    assert client.get("/api/v1/session").json()["context_id"] == original_context
    token = "another-synthetic-launch-000000000000000"
    other = TestClient(
        create_app(lambda: loaded, session_token=token), base_url=ORIGIN, client=("127.0.0.1", 1)
    )
    response = other.post(
        "/api/v1/session", headers={"Origin": ORIGIN, "X-Career-Bootstrap": token}
    )
    assert response.status_code == 200 and response.json()["context_id"] != original_context
    client.cookies.update(other.cookies)
    assert client.get("/api/v1/capabilities").status_code == 401


def test_shell_is_public_but_private_queries_require_launch_capability(browser):
    client, loaded, _ = browser
    before = loaded.settings.database_path.read_bytes()
    for route in ROUTES:
        assert client.get(route).status_code == 200
    assert client.get("/assets/app-abc.js").status_code == 200
    for route in ("/api/v1/capabilities", "/api/v1/opportunities"):
        assert client.get(route).status_code == 401
    login(client)
    assert client.get("/api/v1/capabilities").json()["onboarding"] == "unknown"
    assert loaded.settings.database_path.read_bytes() == before


def test_projection_and_snapshot_match_service_without_private_fields(browser):
    client, loaded, _ = browser
    with Store(loaded.settings.database_path) as store:
        store.refilter(loaded.profile, loaded.settings.filters)
    login(client)
    before = loaded.settings.database_path.read_bytes()
    selected = opportunities(loaded, OpportunityQuery(decision="profile", page_size=1)).items[0]
    response = client.get(
        "/api/v1/opportunities", params={"page_size": 1, "selected_id": selected.job_id}
    )
    assert response.status_code == 200
    result = response.json()
    expected = opportunities(
        loaded,
        OpportunityQuery(
            decision="profile",
            selected_id=selected.job_id,
            page_size=1,
            search_mode="words",
            order="discovery",
        ),
    )
    assert result["total"] == expected.total
    assert result["scope_decisions"] == expected.scope_decisions
    assert result["selected"]["revision"] == selected.revision
    assert result["selected"]["application_url"] == selected.application_url
    serialized = response.text
    for forbidden in (
        "source_html",
        "raw_record",
        "PRIVATE_RAW",
        "database_path",
        str(loaded.settings.database_path),
    ):
        assert forbidden not in serialized
    assert set(result["sources"][0]) == {"status", "completed_at", "last_complete_at"}
    assert loaded.settings.database_path.read_bytes() == before


@pytest.mark.parametrize(
    "params",
    [
        {"search": "PRIVATE_INPUT" * 20},
        {"page": "-1"},
        {"page_size": "100"},
        {"config": "PRIVATE_PATH"},
        {"decision": "hired"},
        {"order": "recorded"},
        {"search": "x" * 2100},
        [("page", "1"), ("page", "2")],
    ],
)
def test_bounded_queries_and_safe_errors(browser, params):
    client = browser[0]
    login(client)
    result = client.get("/api/v1/opportunities", params=params)
    assert result.status_code in {400, 422}
    assert result.json() == {"code": "invalid_request"}


@pytest.mark.parametrize(
    "headers",
    [
        {"Host": "evil.invalid"},
        {"Host": "localhost:8765"},
        {"Origin": "http://127.0.0.1:9999"},
        {"Origin": "https://evil.invalid"},
        {"Origin": "null"},
        {"Sec-Fetch-Site": "cross-site"},
        {"Sec-Fetch-Site": "same-site"},
    ],
)
def test_origin_host_and_fetch_site_fail_closed(browser, headers):
    client = browser[0]
    login(client)
    result = client.get("/api/v1/opportunities", headers=headers)
    assert result.status_code == 403
    assert result.json() == {"code": "access_denied"}


def test_remote_client_and_forged_forwarded_headers_are_denied(browser):
    app = browser[2]
    client = TestClient(app, base_url=ORIGIN, client=("192.0.2.1", 1234))
    assert client.get("/", headers={"X-Forwarded-For": "127.0.0.1"}).status_code == 403


def test_bootstrap_requires_explicit_same_origin_and_rotates_with_launch(browser):
    client, loaded, _ = browser
    assert client.post("/api/v1/session", headers={"X-Career-Bootstrap": TOKEN}).status_code == 403
    assert (
        client.post(
            "/api/v1/session", headers={"Origin": ORIGIN, "X-Career-Bootstrap": "wrong"}
        ).status_code
        == 401
    )
    login(client)
    app = create_app(lambda: loaded, session_token="rotated-synthetic-token-00000000000000")
    other = TestClient(app, base_url=ORIGIN, client=("127.0.0.1", 1234))
    other.cookies.update(client.cookies)
    assert other.get("/api/v1/capabilities").status_code == 401


def test_mutations_docs_traversal_and_bodies_are_not_routes(browser):
    client, loaded, _ = browser
    login(client)
    before = loaded.settings.database_path.read_bytes()
    for route in ("/docs", "/openapi.json", "/profile.local.yml", "/assets/..%2fprofile.local.yml"):
        assert client.get(route).status_code == 404
    assert client.post("/api/v1/opportunities").status_code == 405
    assert (
        client.post(
            "/api/v1/session",
            content="private",
            headers={"Origin": ORIGIN, "X-Career-Bootstrap": TOKEN},
        ).status_code
        == 400
    )
    assert loaded.settings.database_path.read_bytes() == before


def test_missing_storage_and_runtime_errors_never_create_or_echo(browser, tmp_path):
    _, loaded, _ = browser
    path = tmp_path / "missing-private.sqlite3"
    loaded = replace(loaded, settings=loaded.settings.model_copy(update={"database_path": path}))
    client = TestClient(
        create_app(lambda: loaded, session_token=TOKEN), base_url=ORIGIN, client=("127.0.0.1", 1)
    )
    login(client)
    result = client.get("/api/v1/opportunities")
    assert result.status_code == 503 and result.json() == {"code": "catalog_missing"}
    assert not path.exists()
    assert client.get("/api/v1/capabilities").status_code == 200
    assert "no-store" in result.headers["cache-control"]
    assert "frame-ancestors 'none'" in result.headers["content-security-policy"]


def test_corrupt_storage_is_not_mislabeled_as_missing_and_never_repaired(browser, tmp_path):
    _, loaded, _ = browser
    path = tmp_path / "private-corrupt.sqlite3"
    original = b"PRIVATE_INVALID_DATABASE_CONTENT"
    path.write_bytes(original)
    loaded = replace(loaded, settings=loaded.settings.model_copy(update={"database_path": path}))
    client = TestClient(
        create_app(lambda: loaded, session_token=TOKEN), base_url=ORIGIN, client=("127.0.0.1", 1)
    )
    login(client)
    result = client.get("/api/v1/opportunities")
    assert result.status_code == 503 and result.json() == {"code": "unavailable"}
    assert path.read_bytes() == original


def test_permission_failure_is_not_reported_as_proven_absence():
    from types import SimpleNamespace

    from career_intelligence.api.catalog import catalog_missing

    def denied():
        raise PermissionError("PRIVATE_PATH")

    assert catalog_missing(SimpleNamespace(stat=denied)) is False


def test_profile_changes_are_read_fresh_and_never_promote_stale_decisions(browser):
    _, loaded, _ = browser
    current = [loaded]
    client = TestClient(
        create_app(lambda: current[0], session_token=TOKEN),
        base_url=ORIGIN,
        client=("127.0.0.1", 1),
    )
    with Store(loaded.settings.database_path) as store:
        store.refilter(loaded.profile, loaded.settings.filters)
    login(client)
    assert client.get("/api/v1/opportunities").json()["total"] > 0
    prefs = loaded.profile.preferences.model_copy(update={"target_roles": ["Different role"]})
    changed = replace(loaded, profile=loaded.profile.model_copy(update={"preferences": prefs}))
    current[0] = changed
    result = client.get("/api/v1/opportunities").json()
    assert result["total"] == 0 and result["scope_decisions"] == {"not_current": 35}
    assert client.get("/api/v1/opportunities?decision=all").json()["total"] == 35
    assert json.loads(client.get("/api/v1/capabilities").text)["preferences"]["target_roles"] == [
        "Different role"
    ]
