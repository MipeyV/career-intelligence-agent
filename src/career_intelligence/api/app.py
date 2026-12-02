"""Local projections and opt-in search commands over existing workspace services."""

import asyncio
import hashlib
import hmac
import ipaddress
import re
from collections.abc import Callable
from pathlib import Path
from typing import Annotated
from urllib.parse import parse_qsl

from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from starlette.exceptions import HTTPException

from career_intelligence.api.catalog import catalog_missing
from career_intelligence.api.contracts import (
    BrowserQuery,
    Capabilities,
    OpportunitiesView,
    OpportunityView,
    PreferencesView,
    SafeError,
    SessionReady,
    SourceObservation,
    SourceView,
)
from career_intelligence.api.search import COMMAND, SearchSession, install_search_routes
from career_intelligence.config import LoadedConfiguration
from career_intelligence.shared.opportunities import OpportunityQuery, OpportunityReadError
from career_intelligence.workflows.opportunities import opportunities

COOKIE = "career_session"
ROUTES = {"/", "/copilot", "/opportunities", "/applications", "/roadmap", "/profile", "/settings"}
HEADERS = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self'; font-src 'self'; connect-src 'self'; base-uri 'none'; "
        "form-action 'none'; frame-ancestors 'none'; object-src 'none'"
    ),
}


def failure(code: str, status: int) -> JSONResponse:
    return JSONResponse({"code": code}, status_code=status)


def create_app(
    load: Callable[[], LoadedConfiguration],
    *,
    session_token: str,
    port: int = 8765,
    assets: Path | None = None,
    profile_config: Path | None = None,
    edit_profile: bool = False,
) -> FastAPI:
    """The operator supplies configuration/assets; the token is fresh for each launch."""
    if (
        not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", session_token)
        or not 1024 <= port <= 65535
        or (edit_profile and profile_config is None)
    ):
        raise ValueError("Invalid local launch context")
    origin = f"http://127.0.0.1:{port}"
    cookie_name = f"{COOKIE}_{port}"
    context_id = hashlib.sha256(session_token.encode()).hexdigest()
    search_session = SearchSession(profile_config, enabled=edit_profile)
    app = FastAPI(
        title="Career Workspace local API",
        version="1.0.0",
        max_body_size=65536,
        telemetry={
            "tracing": False,
            "metrics": False,
            "logs": False,
            "operation_spans": False,
            "auto_configure": False,
        },
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        responses={
            code: {"model": SafeError}
            for code in (400, 401, 403, 404, 405, 409, 410, 422, 429, 503)
        },
    )

    @app.middleware("http")
    async def local_boundary(request: Request, call_next):
        async def dispatch():
            try:
                local = request.client and ipaddress.ip_address(request.client.host).is_loopback
            except ValueError:
                local = False
            hosts = request.headers.getlist("host")
            origins = request.headers.getlist("origin")
            if (
                not local
                or hosts != [f"127.0.0.1:{port}"]
                or (origins and origins != [origin])
                or request.headers.get("sec-fetch-site") in {"cross-site", "same-site"}
            ):
                return failure("access_denied", 403)
            query = request.scope.get("query_string", b"")
            if len(query) > 2048 or len(request.url.path) > 200:
                return failure("invalid_request", 400)
            pairs = parse_qsl(query.decode("ascii", errors="replace"), keep_blank_values=True)
            if len(pairs) > 8 or len({key for key, _ in pairs}) != len(pairs):
                return failure("invalid_request", 400)
            command = request.method == "POST" and COMMAND.fullmatch(request.url.path) is not None
            if request.url.path.startswith("/api/"):
                bootstrap = request.url.path == "/api/v1/session" and request.method == "POST"
                supplied = (
                    request.headers.get("x-career-bootstrap", "")
                    if bootstrap
                    else request.cookies.get(cookie_name, "")
                )
                if not hmac.compare_digest(supplied.encode(), session_token.encode()):
                    return failure("access_denied", 401)
                if bootstrap and origins != [origin]:
                    return failure("access_denied", 403)
                if request.url.path != "/api/v1/session" and not hmac.compare_digest(
                    request.headers.get("x-career-context", "").encode(), context_id.encode()
                ):
                    return failure("access_denied", 401)
                if command and origins != [origin]:
                    return failure("access_denied", 403)
                if not bootstrap and not command and request.method != "GET":
                    return failure("invalid_request", 405)
            elif request.method != "GET":
                return failure("invalid_request", 405)
            if command:
                if not edit_profile:
                    return failure("editing_disabled", 403)
                length = request.headers.get("content-length", "")
                if (
                    not re.fullmatch(r"[0-9]{1,6}", length)
                    or not 1 <= int(length) <= 65536
                    or "transfer-encoding" in request.headers
                    or request.headers.get("content-type", "").split(";", 1)[0]
                    != "application/json"
                ):
                    return failure("invalid_request", 400)
                try:
                    async with asyncio.timeout(3):
                        body = await request.body()
                    if len(body) != int(length) or len(body) > 65536:
                        return failure("invalid_request", 400)
                except (TimeoutError, RuntimeError, HTTPException):
                    return failure("invalid_request", 400)
            elif (
                request.headers.get("content-length", "0") != "0"
                or "transfer-encoding" in request.headers
            ):
                return failure("invalid_request", 400)
            try:
                response = await call_next(request)
                chunks, size = [], 0
                async for chunk in response.body_iterator:
                    size += len(chunk)
                    if size > 2 * 1024 * 1024:
                        return failure("unavailable", 503)
                    chunks.append(chunk)
                return Response(
                    content=b"".join(chunks),
                    status_code=response.status_code,
                    headers=dict(response.headers),
                )
            except Exception:
                # Never expose profile paths, config values, SQL, source records or errors.
                return failure("unavailable", 503)

        response = await dispatch()
        response.headers.update(HEADERS)
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid_query(_request, _error):
        return failure("invalid_request", 422)

    @app.exception_handler(HTTPException)
    async def missing_route(_request, error):
        return failure(
            "not_found" if error.status_code == 404 else "invalid_request", error.status_code
        )

    @app.post("/api/v1/session", response_model=SessionReady)
    def session(response: Response):
        response.set_cookie(
            cookie_name, session_token, httponly=True, samesite="strict", path="/api/"
        )
        return SessionReady(context_id=context_id)

    @app.get("/api/v1/session", response_model=SessionReady)
    def session_context():
        # A cookie-authorized reload recovers its non-secret binding, never the token.
        return SessionReady(context_id=context_id)

    @app.get("/api/v1/capabilities", response_model=Capabilities)
    def capabilities():
        loaded = load()
        prefs = loaded.profile.preferences
        sources = tuple(
            SourceView(
                company=company.name,
                provider=source.provider,
                enabled=source.enabled,
                supported=source.provider == "greenhouse",
            )
            for company in loaded.watchlist.companies
            for source in company.sources
        )
        if len(sources) > 200:
            return failure("unavailable", 503)
        return Capabilities(
            mode="local_profile_editor" if edit_profile else "local_read_only",
            search_editing=edit_profile,
            preferences=PreferencesView(
                target_roles=tuple(prefs.target_roles),
                locations=tuple(prefs.locations),
                desired_levels=tuple(prefs.target_seniority),
                availability=prefs.availability,
            ),
            sources=sources,
        )

    @app.get("/api/v1/opportunities", response_model=OpportunitiesView)
    def browse(query: Annotated[BrowserQuery, Query()]):
        selected = query.model_dump()
        if selected["decision"] == "all":
            selected["decision"] = None
        loaded = load()
        try:
            page = opportunities(
                loaded, OpportunityQuery(**selected, search_mode="words", order="discovery")
            )
        except OpportunityReadError:
            code = (
                "catalog_missing"
                if catalog_missing(loaded.settings.database_path)
                else "unavailable"
            )
            return failure(code, 503)
        return OpportunitiesView(
            total=page.total,
            page=page.page,
            page_size=page.page_size,
            decisions=page.decisions,
            scope_decisions=page.scope_decisions,
            scope_reasons=page.scope_reasons,
            company_count=page.company_count,
            availability=page.availability,
            items=tuple(OpportunityView.model_validate(item.model_dump()) for item in page.items),
            selected=OpportunityView.model_validate(page.selected.model_dump())
            if page.selected
            else None,
            sources=tuple(
                SourceObservation(
                    status=source.status,
                    completed_at=source.completed_at,
                    last_complete_at=source.last_complete_at,
                )
                for source in page.sources
            ),
            source_count=page.source_count,
        )

    @app.get("/assets/{name}", include_in_schema=False)
    def asset(name: str):
        if assets and re.fullmatch(r"[A-Za-z0-9_-]+\.(?:js|css)", name):
            directory = (assets / "assets").resolve()
            path = (directory / name).resolve()
            if path.is_relative_to(directory) and path.is_file():
                return FileResponse(path)
        return failure("not_found", 404)

    @app.get("/third-party-notices.txt", include_in_schema=False)
    def notices():
        if assets and (assets / "third-party-notices.txt").is_file():
            return FileResponse(assets / "third-party-notices.txt", media_type="text/plain")
        return failure("not_found", 404)

    @app.get("/{route:path}", include_in_schema=False)
    def shell(route: str):
        if f"/{route}" not in ROUTES:
            return failure("not_found", 404)
        if assets and (assets / "index.html").is_file():
            return FileResponse(assets / "index.html")
        return failure("unavailable", 503)

    install_search_routes(app, search_session)
    return app
