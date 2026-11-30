"""Opt-in private proposal caching, composed outside the matching validator."""

import hashlib
import re
from copy import deepcopy
from dataclasses import asdict
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Literal

from career_intelligence.analysis.matching import proposals
from career_intelligence.analysis.matching.proposals import (
    ProposalResult,
    propose_matching_local,
    replay_matching_proposal,
)
from career_intelligence.config import MatchingProposalLimits
from career_intelligence.persistence.matching_cache import (
    InvalidMatchingCacheEntry,
    load_proposal,
    save_proposal,
)
from career_intelligence.persistence.sqlite import StorageError
from career_intelligence.providers.contracts import (
    BudgetExhaustedError,
    BudgetUnavailableError,
    InvalidProviderOutputError,
    OutputLimitError,
    response_text,
)
from career_intelligence.shared.analysis_cache import MatchingCacheIdentity
from career_intelligence.shared.hashing import canonical_hash
from career_intelligence.shared.validation import ConfigurationError, StructuredModel


class CachedMatchingResult(StructuredModel):
    schema_version: Literal[1] = 1
    cache_key: str | None
    model_revision: str | None = None
    cache_status: Literal[
        "bypassed",
        "not_stored",
        "hit",
        "stored",
        "existing",
        "refreshed",
        "rejected",
        "unavailable",
        "write_failed",
    ]
    result: ProposalResult


def _runtime(local):
    packages = ["career-intelligence", "pydantic"]
    if local:
        packages += ["langchain-core", "langchain-ollama", "ollama", "langsmith", "httpx"]
    result = {}
    for package in packages:
        try:
            result[package] = version(package)
        except PackageNotFoundError:
            result[package] = None
    return result


class _CachedProvider:
    def __init__(
        self,
        path,
        revision,
        profile,
        policy,
        limits,
        fixture,
        settings,
        sharing,
        model_revision,
        refresh,
    ):
        self.path, self.revision = path, revision
        self.profile, self.policy, self.limits = profile, policy, limits
        self.fixture, self.settings, self.sharing = fixture, settings, sharing
        self.model_revision, self.refresh = model_revision, refresh
        self.status, self.identity, self.response = "bypassed", None, None
        self.attempts, self.fixture_reads, self.provider = 0, 0, None

    def wrap(self, provider):
        self.provider = provider
        return self

    async def generate(self, request):
        local = self.settings is not None
        binding = {"runtime": _runtime(local), "limits": self.limits.model_dump(mode="json")}
        fixture = None
        if local:
            binding.update(
                settings=self.settings.model_dump(mode="json"),
                sharing=self.sharing.model_dump(mode="json"),
                model_revision=self.model_revision,
            )
        else:
            self.fixture_reads = 1
            with self.fixture.open("rb") as stream:
                payload = stream.read(self.limits.max_output_bytes + 1)
            if len(payload) > self.limits.max_output_bytes:
                raise OutputLimitError
            fixture = payload.decode("utf-8")
            binding["fixture_sha256"] = hashlib.sha256(payload).hexdigest()
        self.identity = MatchingCacheIdentity(
            job_id=self.revision["job_id"],
            revision=self.revision["number"],
            revision_fingerprint=self.revision["fingerprint"],
            profile_sha256=canonical_hash(self.profile.model_dump(mode="json")),
            policy_sha256=canonical_hash(self.policy.model_dump(mode="json")),
            request_sha256=canonical_hash(
                {
                    "request": asdict(request),
                    "prompt_version": proposals.PROMPT_VERSION,
                    "result_schema": ProposalResult.model_json_schema(),
                }
            ),
            provider_sha256=canonical_hash(
                {"provider": "ollama" if local else "fixture", **binding}
            ),
        )
        if not self.refresh:
            try:
                cached = load_proposal(self.path, self.identity)
            except InvalidMatchingCacheEntry:
                self.status = "rejected"
                raise InvalidProviderOutputError from None
            except StorageError:
                self.status = "unavailable"
                raise
            if cached is not None:
                self.status = "hit"
                return cached
        self.status = "not_stored"
        self.attempts = 1
        try:
            response = await self.provider.generate(request) if local else fixture
            self.response = response_text(response)
            return response
        except (BudgetExhaustedError, BudgetUnavailableError):
            self.attempts = 0
            raise


async def matching_with_cache(
    path: Path,
    revision,
    profile,
    policy,
    *,
    limits,
    fixture: Path | None = None,
    settings=None,
    sharing=None,
    model_revision: str | None = None,
    refresh: bool = False,
    budget=None,
    transport=None,
) -> CachedMatchingResult:
    """Revalidate every hit after current consent/input gates; save only grounded drafts."""
    revision, profile, policy = (
        deepcopy(revision),
        profile.model_copy(deep=True),
        policy.model_copy(deep=True),
    )
    try:
        limits = MatchingProposalLimits.model_validate(limits.model_dump(warnings=False))
    except (ValueError, TypeError, AttributeError):
        raise ConfigurationError("Invalid matching proposal cache limits") from None
    if type(refresh) is not bool:
        raise ConfigurationError("Matching cache refresh must be explicit")
    if (fixture is None) == (settings is None):
        raise ConfigurationError("Select a fixture or configured local matching provider")
    if settings is not None:
        if not isinstance(model_revision, str) or not re.fullmatch(
            r"(?:sha256:)?[a-f0-9]{64}", model_revision
        ):
            raise ConfigurationError("Cached Ollama requires a declared SHA-256 model revision")
        if sharing is None:
            raise ConfigurationError("Local matching requires explicit sharing settings")
        settings, sharing = settings.model_copy(deep=True), sharing.model_copy(deep=True)
        model_revision = model_revision.removeprefix("sha256:")
    elif model_revision is not None or budget is not None or transport is not None:
        raise ConfigurationError(
            "Fixture matching does not use model revisions or inference budgets"
        )
    wrapped = _CachedProvider(
        path, revision, profile, policy, limits, fixture, settings, sharing, model_revision, refresh
    )
    result = await (
        propose_matching_local(
            revision,
            profile,
            policy,
            limits=limits,
            settings=settings,
            sharing=sharing,
            transport=transport,
            budget=budget,
            provider_wrapper=wrapped.wrap,
        )
        if settings is not None
        else replay_matching_proposal(
            revision,
            profile,
            policy,
            fixture,
            limits=limits,
            provider_wrapper=wrapped.wrap,
        )
    )
    if wrapped.status == "hit" and result.status != "complete":
        wrapped.status = "rejected"
    if result.status == "complete" and wrapped.response is not None:
        try:
            wrapped.status = save_proposal(
                path, wrapped.identity, wrapped.response, refresh=refresh
            )
        except StorageError:
            wrapped.status = "write_failed"
    result = result.model_copy(
        update={"provider_attempts": wrapped.attempts, "fixture_reads": wrapped.fixture_reads}
    )
    return CachedMatchingResult(
        cache_key=wrapped.identity.key if wrapped.identity else None,
        model_revision=model_revision,
        cache_status=wrapped.status,
        result=result,
    )
