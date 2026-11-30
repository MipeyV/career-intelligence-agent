"""Versioned source-only extraction cache identity; hashes contain no request text."""

from typing import Annotated, Literal

from pydantic import Field

from career_intelligence.shared.hashing import canonical_hash
from career_intelligence.shared.validation import StructuredModel

Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class ExtractionCacheIdentity(StructuredModel):
    cache_version: Literal[1] = 1
    evaluator_version: Literal[1] = 1
    job_id: Annotated[str, Field(min_length=1, max_length=4096)]
    revision: Annotated[int, Field(ge=1)]
    revision_fingerprint: Digest
    request_sha256: Digest
    provider_sha256: Digest

    @property
    def key(self) -> str:
        return canonical_hash(self.model_dump(mode="json"))


class MatchingCacheIdentity(ExtractionCacheIdentity):
    profile_sha256: Digest
    policy_sha256: Digest
