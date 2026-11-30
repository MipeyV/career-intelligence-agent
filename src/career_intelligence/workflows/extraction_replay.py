"""Read-only response replay against explicit source references, without inference."""

import hashlib
import platform
from copy import deepcopy
from dataclasses import asdict
from importlib.metadata import version
from pathlib import Path

from career_intelligence.analysis.extraction import extract_revision
from career_intelligence.analysis.extraction_comparison import (
    COMPARISON_VERSION,
    compare_extraction_reference,
)
from career_intelligence.analysis.extraction_review import (
    ExtractionReviewDocument,
    validate_extraction_review,
)
from career_intelligence.config import ExtractionLimits
from career_intelligence.providers.fixture import SnapshotFixtureProvider
from career_intelligence.shared.hashing import canonical_hash
from career_intelligence.shared.validation import ConfigurationError


async def replay_extraction_reference(
    revision: dict, document: ExtractionReviewDocument, path: Path, *, limits: ExtractionLimits
) -> dict:
    revision = deepcopy(revision)
    limits = limits.model_copy(deep=True)
    try:
        document = ExtractionReviewDocument.model_validate(
            document.model_dump(mode="json", warnings="error")
        )
    except (ValueError, RecursionError):
        raise ConfigurationError("Cannot replay an invalid extraction reference") from None
    reference = validate_extraction_review(revision, document)
    provider = SnapshotFixtureProvider(Path(path), limits.max_output_bytes)
    result = await extract_revision(revision, provider, provider_name="fixture", limits=limits)
    complete = provider.payload is not None and len(provider.payload) <= limits.max_output_bytes
    return {
        "schema_version": 1,
        "scope": "fixture_evidence_comparison_only",
        "comparison_version": COMPARISON_VERSION,
        "runtime": {"python": platform.python_version(), "pydantic": version("pydantic")},
        "model_calls": 0,
        "historical_generation_verified": False,
        "reference": reference,
        "fixture": {
            "origin": "user_selected_file",
            "read_attempts": provider.read_attempts,
            "bytes_read": len(provider.payload) if provider.payload is not None else None,
            "complete_bytes": complete if provider.payload is not None else None,
            "response_sha256": hashlib.sha256(provider.payload).hexdigest() if complete else None,
        },
        "validation": {
            "status": result.status,
            "diagnostic": result.diagnostic.model_dump(mode="json") if result.diagnostic else None,
            "prompt_version": result.prompt_version,
            "input_sha256": result.input_sha256,
            "request_sha256": canonical_hash(asdict(provider.request))
            if provider.request
            else None,
            "fixture_invocations": result.provider_attempts,
            "limits": limits.model_dump(mode="json"),
        },
        "comparison": compare_extraction_reference(revision, document, result.extraction)
        if result.status == "complete"
        else {"status": "not_compared", "fields": None},
    }
