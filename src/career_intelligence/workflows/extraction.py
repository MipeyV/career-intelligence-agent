"""Opt-in source-only extraction cache; deterministic discovery remains independent."""

import hashlib
import re
from copy import deepcopy
from dataclasses import asdict
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Literal

from career_intelligence.analysis import extraction
from career_intelligence.analysis.extraction import (
    ExtractionDiagnostic,
    ExtractionResult,
    extract_revision,
)
from career_intelligence.config import ExtractionLimits
from career_intelligence.persistence.extraction_cache import (
    InvalidCacheEntry,
    load_extraction,
    save_extraction,
)
from career_intelligence.persistence.sqlite import StorageError
from career_intelligence.providers.budgeted import BudgetedProvider
from career_intelligence.providers.contracts import (
    BudgetExhaustedError,
    BudgetGate,
    BudgetUnavailableError,
    InvalidProviderOutputError,
    OutputLimitError,
    ProviderRequest,
    ProviderResponse,
    response_text,
)
from career_intelligence.providers.fixture import FixtureProvider
from career_intelligence.providers.ollama import OllamaProvider
from career_intelligence.shared.analysis_cache import ExtractionCacheIdentity
from career_intelligence.shared.hashing import canonical_hash
from career_intelligence.shared.validation import ConfigurationError, StructuredModel


class CachedExtractionResult(StructuredModel):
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
    result: ExtractionResult


def _versions(local: bool) -> dict:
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
    def __init__(self, path, revision, provider, limits, model_revision, refresh, budget):
        self.path = path
        self.revision = revision
        self.provider = provider
        self.limits = limits
        self.model_revision = model_revision
        self.refresh = refresh
        self.budget = budget
        self.status = "bypassed"
        self.identity = None
        self.response = None
        self.attempts = 0

    async def generate(self, request: ProviderRequest) -> str | ProviderResponse:
        local = isinstance(self.provider, OllamaProvider)
        binding = {"runtime": _versions(local), "limits": self.limits.model_dump(mode="json")}
        fixture = None
        if local:
            binding.update(
                settings=self.provider.settings.model_dump(mode="json"),
                provider_limits=self.provider.limits.model_dump(mode="json"),
                model_revision=self.model_revision,
            )
        else:
            # Read once: a fixture changed across an await cannot poison another key.
            self.attempts = 1
            with self.provider.path.open("rb") as stream:
                payload = stream.read(
                    min(self.provider.max_bytes, self.limits.max_output_bytes) + 1
                )
            if len(payload) > min(self.provider.max_bytes, self.limits.max_output_bytes):
                self.attempts = 1
                raise OutputLimitError
            fixture = payload.decode("utf-8")
            self.attempts = 0
            binding.update(
                fixture_sha256=hashlib.sha256(payload).hexdigest(),
                max_bytes=self.provider.max_bytes,
            )
        self.identity = ExtractionCacheIdentity(
            job_id=self.revision["job_id"],
            revision=self.revision["number"],
            revision_fingerprint=self.revision["fingerprint"],
            request_sha256=canonical_hash(
                {
                    "request": asdict(request),
                    "prompt_version": extraction.PROMPT_VERSION,
                    "result_schema": ExtractionResult.model_json_schema(),
                }
            ),
            provider_sha256=canonical_hash(
                {"provider": "ollama" if local else "fixture", **binding}
            ),
        )
        if not self.refresh:
            try:
                cached = load_extraction(self.path, self.identity)
            except InvalidCacheEntry:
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
            provider = (
                BudgetedProvider(self.provider, self.budget) if self.budget else self.provider
            )
            response = await provider.generate(request) if local else fixture
            self.response = response_text(response)
        except (BudgetExhaustedError, BudgetUnavailableError):
            self.attempts = 0
            raise
        return response


async def extract_with_cache(
    path: Path,
    revision: dict,
    provider: FixtureProvider | OllamaProvider,
    *,
    limits: ExtractionLimits,
    model_revision: str | None = None,
    refresh: bool = False,
    budget: BudgetGate | None = None,
) -> CachedExtractionResult:
    """Revalidate every hit; save only complete grounded output after one attempt.

    Concurrent misses may both execute; first committed success wins unless refresh
    explicitly requests replacement. No writer lock spans a provider await.
    """
    snapshot = deepcopy(revision)
    limits = limits.model_copy(deep=True)
    if isinstance(provider, OllamaProvider):
        if model_revision is None or not re.fullmatch(r"(?:sha256:)?[a-f0-9]{64}", model_revision):
            raise ConfigurationError("Cached Ollama requires a declared SHA-256 model revision")
        model_revision = model_revision.removeprefix("sha256:")
        provider = OllamaProvider(
            provider.settings.model_copy(deep=True),
            provider.limits.model_copy(deep=True),
            transport=provider.transport,
        )
    elif isinstance(provider, FixtureProvider):
        if model_revision is not None:
            raise ConfigurationError("Model revision is only supported for cached Ollama")
        if type(provider.max_bytes) is not int or not 1 <= provider.max_bytes <= 1_048_576:
            raise ConfigurationError("Fixture response limit must be between 1 byte and 1 MiB")
    else:
        raise ConfigurationError("Extraction caching supports fixture or local Ollama only")
    wrapped = _CachedProvider(path, snapshot, provider, limits, model_revision, refresh, budget)
    result = await extract_revision(
        snapshot,
        wrapped,
        provider_name="ollama" if isinstance(provider, OllamaProvider) else "fixture",
        limits=limits,
        model_name=provider.settings.model if isinstance(provider, OllamaProvider) else None,
    )
    if wrapped.status == "hit" and result.status != "complete":
        wrapped.status = "rejected"
    elif wrapped.status in {"rejected", "unavailable"}:
        result = result.model_copy(
            update={
                "diagnostic": ExtractionDiagnostic(
                    reason="cache_integrity"
                    if wrapped.status == "rejected"
                    else "cache_unavailable"
                )
            }
        )
    if result.status == "complete" and wrapped.response is not None:
        try:
            wrapped.status = save_extraction(
                path, wrapped.identity, wrapped.response, refresh=refresh
            )
        except StorageError:
            wrapped.status = "write_failed"
    # Attempts describe this invocation, including failures before a provider is called.
    result = result.model_copy(update={"provider_attempts": wrapped.attempts})
    return CachedExtractionResult(
        cache_key=wrapped.identity.key if wrapped.identity else None,
        model_revision=model_revision,
        cache_status=wrapped.status,
        result=result,
    )
