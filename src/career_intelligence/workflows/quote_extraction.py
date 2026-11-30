"""Fixture-only experiment: no local/cloud inference, cache or budget operations."""

import asyncio
import hashlib
import json
import platform
from copy import deepcopy
from dataclasses import asdict
from importlib.metadata import version
from pathlib import Path

from career_intelligence.analysis.extraction import JobExtraction
from career_intelligence.analysis.quote_extraction import (
    PROMPT_VERSION,
    build_quote_catalog,
    quote_request,
    quote_response_template,
    resolve_quote_response,
)
from career_intelligence.config import ExtractionLimits
from career_intelligence.providers.contracts import OutputLimitError
from career_intelligence.providers.fixture import SnapshotFixtureProvider
from career_intelligence.shared.hashing import canonical_hash


async def replay_quote_extraction(
    revision: dict, limits: ExtractionLimits, *, response_path: Path | None = None
) -> dict:
    revision = deepcopy(revision)
    limits = limits.model_copy(deep=True)
    catalog = build_quote_catalog(revision, limits)
    request = quote_request(catalog, limits)
    report = {
        "schema_version": 1,
        "scope": "experimental_quote_id_fixture",
        "prompt_version": PROMPT_VERSION,
        "catalog_version": catalog.catalog_version,
        "catalog_sha256": catalog.sha256,
        "job_id": catalog.job_id,
        "revision": catalog.revision,
        "revision_fingerprint": catalog.revision_fingerprint,
        "input_sha256": hashlib.sha256(request.content.encode("utf-8")).hexdigest(),
        "request_sha256": canonical_hash(asdict(request)),
        "response_schema_sha256": canonical_hash(json.loads(request.response_schema_json)),
        "resolved_schema_sha256": canonical_hash(JobExtraction.model_json_schema()),
        "limits": limits.model_dump(mode="json"),
        "runtime": {"python": platform.python_version(), "pydantic": version("pydantic")},
        "model_calls": 0,
        "review_required": True,
        "reviewed_by": None,
        "reviewed_on": None,
        "historical_generation_verified": False,
        "fixture_read_attempts": 0,
        "response_bytes_read": None,
        "response_bytes_complete": None,
        "response_sha256": None,
        "status": "input_limit",
        "reason": None,
        "field": None,
        "extraction": None,
    }
    if len(request.content.encode("utf-8")) > limits.max_input_bytes:
        return report
    if response_path is None:
        report.update(
            status="catalog",
            catalog=catalog.model_dump(mode="json"),
            response_schema=json.loads(request.response_schema_json),
            response_template=quote_response_template(catalog),
        )
        return report
    provider = SnapshotFixtureProvider(Path(response_path), limits.max_output_bytes)
    try:
        response = await asyncio.wait_for(
            provider.generate(request), timeout=limits.timeout_seconds
        )
    except OutputLimitError:
        report["status"] = "output_limit"
    except UnicodeError:
        report.update(status="invalid_output", reason="encoding_invalid")
    except TimeoutError:
        report["status"] = "timeout"
    except Exception:
        report["status"] = "fixture_unavailable"
    else:
        result = resolve_quote_response(catalog, response, max_bytes=limits.max_output_bytes)
        report.update(
            status=result.status,
            reason=result.reason,
            field=result.field,
            extraction=result.extraction.model_dump(mode="json") if result.extraction else None,
        )
    complete = provider.payload is not None and len(provider.payload) <= limits.max_output_bytes
    report.update(
        fixture_read_attempts=provider.read_attempts,
        response_bytes_read=len(provider.payload) if provider.payload is not None else None,
        response_bytes_complete=complete if provider.payload is not None else None,
        response_sha256=hashlib.sha256(provider.payload).hexdigest() if complete else None,
    )
    return report
