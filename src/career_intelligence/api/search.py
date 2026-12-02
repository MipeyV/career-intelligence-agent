"""Bounded ephemeral commands over existing private-profile services; no inference/history store."""

import json
import re
import secrets
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from career_intelligence.api.contracts import (
    SearchConfirm,
    SearchDraft,
    SearchMessage,
    SearchPreviewRequest,
    SearchRefilter,
    SearchStart,
    SearchValues,
    SearchVocabulary,
)
from career_intelligence.workflows.profile import (
    ProfileEditError,
    ProfilePreview,
    ProfileSnapshot,
    SearchIntentError,
    editable,
    preview_profile,
    propose_search,
    read_snapshot,
    refilter_snapshot,
    save_profile,
    search_catalog,
)

FIELDS = {"roles": "target_roles", "locations": "locations", "levels": "target_seniority"}
COMMAND = re.compile(
    r"^/api/v1/search/drafts(?:/[A-Za-z0-9_-]{32}/(?:message|preview|confirm|refilter))?$"
)


class SearchCommandError(RuntimeError):
    def __init__(self, code, status=409):
        self.code, self.status = code, status
        super().__init__(code)


def values(snapshot):
    prefs = json.loads(snapshot.profile_json)["preferences"]
    return SearchValues(**{name: prefs[field] for name, field in FIELDS.items()})


@dataclass
class _Draft:
    snapshot: ProfileSnapshot
    values: SearchValues
    created: float
    revision: int = 0
    turns: int = 0
    status: str = "draft"
    preview: ProfilePreview | None = None
    preview_id: str | None = None
    question: str | None = None


class SearchSession:
    def __init__(self, config: Path | None, *, enabled=False, clock=time.monotonic):
        self.config, self.enabled, self.clock = config, enabled, clock
        self._drafts, self._lock = {}, threading.RLock()

    def _snapshot(self):
        if not self.enabled or self.config is None:
            raise SearchCommandError("editing_disabled", 403)
        snapshot = read_snapshot(self.config)
        editable(snapshot, True)
        return snapshot

    def _current(self, draft):
        current = self._snapshot()
        old = draft.snapshot
        if (current.workspace_id, current.context_sha, current.profile_sha) != (
            old.workspace_id,
            old.context_sha,
            old.profile_sha,
        ):
            raise SearchCommandError("profile_conflict")
        return current

    def _get(self, key):
        if not self.enabled:
            raise SearchCommandError("editing_disabled", 403)
        draft = self._drafts.get(key)
        if draft is None or self.clock() - draft.created > 1800:
            raise SearchCommandError("proposal_expired", 410)
        self._current(draft)
        return draft

    def _view(self, key, draft):
        catalog = search_catalog(
            draft.snapshot.loaded.profile, draft.snapshot.loaded.settings.filters
        )
        return SearchDraft(
            draft_id=key,
            revision=draft.revision,
            values=draft.values,
            current=values(draft.snapshot),
            vocabulary=SearchVocabulary(
                roles=list(catalog.roles),
                locations=list(catalog.locations),
                levels=list(catalog.levels),
            ),
            turns=draft.turns,
            status=draft.status,
            preview_id=draft.preview_id,
            question=draft.question,
        )

    def start(self, request: SearchStart):
        with self._lock:
            snapshot = self._snapshot()
            self._drafts = {
                k: v for k, v in self._drafts.items() if self.clock() - v.created <= 1800
            }
            if request.replace_id:
                self._drafts.pop(request.replace_id, None)
            if len(self._drafts) >= 8:
                raise SearchCommandError("proposal_expired", 429)
            key = secrets.token_urlsafe(24)
            draft = _Draft(snapshot, values(snapshot), self.clock())
            if request.message:
                self._message(draft, request.message, request.questions)
            self._drafts[key] = draft
            return self._view(key, draft)

    def get(self, key):
        with self._lock:
            return self._view(key, self._get(key))

    def _check_revision(self, draft, revision):
        if draft.revision != revision or draft.status == "uncertain":
            raise SearchCommandError("profile_conflict")

    def _message(self, draft, message, questions):
        if draft.turns >= 6:
            raise SearchCommandError("invalid_criteria", 422)
        catalog = search_catalog(
            draft.snapshot.loaded.profile, draft.snapshot.loaded.settings.filters
        )
        proposal = propose_search(message, catalog)
        candidate = draft.values.model_dump()
        recognized = False
        if not proposal.blocked:
            for name in FIELDS:
                proposed = getattr(proposal, name)
                if proposed is not None:
                    before = candidate[name] if proposal.additive else []
                    candidate[name] = list(dict.fromkeys([*before, *proposed]))
                    recognized = True
        draft.values = SearchValues.model_validate(candidate)
        draft.turns += 1
        draft.revision += 1
        draft.preview, draft.preview_id = None, None
        draft.status = (
            "blocked" if proposal.blocked else "proposed" if recognized else "unrecognized"
        )
        draft.question = None
        if questions and not proposal.blocked:
            draft.question = (
                "role"
                if not proposal.roles
                else "location"
                if not proposal.locations
                else "level"
                if not proposal.levels
                else None
            )

    def message(self, key, request: SearchMessage):
        with self._lock:
            draft = self._get(key)
            self._check_revision(draft, request.revision)
            self._message(draft, request.message, request.questions)
            return self._view(key, draft)

    def preview(self, key, request: SearchPreviewRequest):
        with self._lock:
            draft = self._get(key)
            self._check_revision(draft, request.revision)
            candidate = json.loads(draft.snapshot.profile_json)
            for name, field in FIELDS.items():
                candidate["preferences"][field] = list(getattr(request.values, name))
            preview = preview_profile(draft.snapshot, candidate, enabled=True)
            draft.preview, draft.preview_id = preview, secrets.token_urlsafe(24)
            draft.values = SearchValues(
                **{
                    name: json.loads(preview.candidate_json)["preferences"][field]
                    for name, field in FIELDS.items()
                }
            )
            draft.status, draft.question = "preview", None
            draft.revision += 1
            return self._view(key, draft)

    def confirm(self, key, request: SearchConfirm):
        with self._lock:
            draft = self._get(key)
            if draft.status in {"saved", "refiltered"} and draft.preview_id == request.preview_id:
                return self._view(key, draft)  # Known receipt, no repeated write.
            self._check_revision(draft, request.revision)
            if draft.status != "preview" or draft.preview_id != request.preview_id:
                raise SearchCommandError("proposal_expired")
            draft.status = (
                "uncertain"  # Consume before the side effect, including ambiguous errors.
            )
            try:
                snapshot = save_profile(draft.preview, confirmed=True, enabled=True)
            except ProfileEditError as error:
                if error.code == "no_changes":
                    snapshot = self._current(draft)
                elif error.code == "conflict":
                    raise SearchCommandError("profile_conflict") from None
                else:
                    raise SearchCommandError("action_uncertain") from None
            draft.snapshot, draft.preview = snapshot, None
            draft.status = "saved"
            draft.revision += 1
            return self._view(key, draft)

    def refilter(self, key, request: SearchRefilter):
        with self._lock:
            draft = self._get(key)
            if draft.status == "refiltered":
                return self._view(key, draft)
            self._check_revision(draft, request.revision)
            if draft.status != "saved":
                raise SearchCommandError("proposal_expired")
            draft.status = "uncertain"
            try:
                refilter_snapshot(draft.snapshot, enabled=True)
            except ProfileEditError:
                raise SearchCommandError("refilter_failed") from None
            draft.status = "refiltered"
            draft.revision += 1
            return self._view(key, draft)


def install_search_routes(app: FastAPI, session: SearchSession):
    @app.exception_handler(SearchCommandError)
    async def command_error(_request, error):
        return JSONResponse({"code": error.code}, status_code=error.status)

    @app.exception_handler(ProfileEditError)
    @app.exception_handler(SearchIntentError)
    async def profile_error(_request, _error):
        return JSONResponse({"code": "invalid_criteria"}, status_code=422)

    @app.post("/api/v1/search/drafts", response_model=SearchDraft)
    def start(request: SearchStart):
        return session.start(request)

    @app.get("/api/v1/search/drafts/{key}", response_model=SearchDraft)
    def get(key: str):
        return session.get(key)

    @app.post("/api/v1/search/drafts/{key}/message", response_model=SearchDraft)
    def message(key: str, request: SearchMessage):
        return session.message(key, request)

    @app.post("/api/v1/search/drafts/{key}/preview", response_model=SearchDraft)
    def preview(key: str, request: SearchPreviewRequest):
        return session.preview(key, request)

    @app.post("/api/v1/search/drafts/{key}/confirm", response_model=SearchDraft)
    def confirm(key: str, request: SearchConfirm):
        return session.confirm(key, request)

    @app.post("/api/v1/search/drafts/{key}/refilter", response_model=SearchDraft)
    def refilter(key: str, request: SearchRefilter):
        return session.refilter(key, request)
