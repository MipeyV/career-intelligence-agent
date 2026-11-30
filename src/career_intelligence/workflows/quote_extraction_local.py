"""Explicit local quote-ID inference, with mandatory fresh persistent reservation."""

import asyncio
import hashlib
import json
import platform
from copy import deepcopy
from dataclasses import asdict
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from career_intelligence.analysis.extraction import JobExtraction
from career_intelligence.analysis.quote_extraction import (
    PROMPT_VERSION,
    build_quote_catalog,
    quote_request,
    resolve_quote_response,
)
from career_intelligence.config import ExtractionLimits, InferenceBudgetPolicy, OllamaSettings
from career_intelligence.providers.budgeted import BudgetedProvider
from career_intelligence.providers.contracts import (
    PROVIDER_OUTPUT_REASONS,
    BudgetExhaustedError,
    BudgetUnavailableError,
    InvalidProviderOutputError,
    OutputLimitError,
    ProviderNotInstalledError,
    response_text,
)
from career_intelligence.providers.ollama import OllamaProvider
from career_intelligence.shared.hashing import canonical_hash
from career_intelligence.workflows.budgets import PersistentBudgetGate


def _runtime() -> dict:
    result = {"python": platform.python_version()}
    for package in (
        "pydantic",
        "langchain-core",
        "langchain-ollama",
        "ollama",
        "langsmith",
        "httpx",
    ):
        try:
            result[package] = version(package)
        except PackageNotFoundError:
            result[package] = None
    return result


async def extract_quote_ids_local(
    revision: dict,
    settings: OllamaSettings,
    limits: ExtractionLimits,
    *,
    path: Path,
    policy: InferenceBudgetPolicy,
    transport=None,
) -> dict:
    """One charged provider invocation, never an implicit fallback or approved review."""
    revision = deepcopy(revision)
    settings = OllamaSettings.model_validate(settings.model_dump(mode="json", warnings="error"))
    limits = ExtractionLimits.model_validate(limits.model_dump(mode="json", warnings="error"))
    policy = InferenceBudgetPolicy.model_validate(policy.model_dump(mode="json", warnings="error"))
    path = Path(path)
    catalog = build_quote_catalog(revision, limits)
    request = quote_request(catalog, limits)
    gate = PersistentBudgetGate(path, policy, "extraction")
    report = {
        "schema_version": 1,
        "scope": "experimental_quote_id_local",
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
        "provider": "ollama",
        "provider_settings": settings.model_dump(mode="json"),
        "provider_settings_sha256": canonical_hash(settings.model_dump(mode="json")),
        "model_identity_verified": False,
        "limits": limits.model_dump(mode="json"),
        "runtime": _runtime(),
        "provider_attempts": 0,
        "review_required": True,
        "reviewed_by": None,
        "reviewed_on": None,
        "returned_text_sha256": None,
        "status": "input_limit",
        "reason": None,
        "field": None,
        "extraction": None,
    }
    if len(request.content.encode("utf-8")) <= limits.max_input_bytes:
        if not catalog.quotes:
            report["status"] = "empty_catalog"
        else:
            provider = OllamaProvider(settings, limits, transport=transport)
            report["provider_attempts"] = 1
            try:
                response = await asyncio.wait_for(
                    BudgetedProvider(provider, gate).generate(request),
                    timeout=limits.timeout_seconds,
                )
            except (BudgetExhaustedError, BudgetUnavailableError) as exc:
                report.update(
                    status="budget_exhausted"
                    if isinstance(exc, BudgetExhaustedError)
                    else "budget_unavailable",
                    provider_attempts=0,
                )
            except ProviderNotInstalledError:
                report["status"] = "provider_not_installed"
            except OutputLimitError:
                report["status"] = "output_limit"
            except InvalidProviderOutputError as exc:
                reason = getattr(exc, "reason", None)
                if (
                    type(reason) is not str
                    or reason not in PROVIDER_OUTPUT_REASONS
                    or reason == "unspecified"
                ):
                    reason = "provider_invalid"
                report.update(status="invalid_output", reason=reason)
            except UnicodeError:
                report.update(status="invalid_output", reason="encoding_invalid")
            except TimeoutError:
                report["status"] = "timeout"
            except Exception:
                report["status"] = "provider_unavailable"
            else:
                text = response_text(response)
                if isinstance(text, str):
                    try:
                        payload = text.encode("utf-8")
                    except UnicodeError:
                        pass
                    else:
                        if len(payload) <= limits.max_output_bytes:
                            report["returned_text_sha256"] = hashlib.sha256(payload).hexdigest()
                result = resolve_quote_response(catalog, text, max_bytes=limits.max_output_bytes)
                report.update(
                    status=result.status,
                    reason=result.reason,
                    field=result.field,
                    extraction=result.extraction.model_dump(mode="json")
                    if result.extraction
                    else None,
                )
    report["provider_attempts"] = int(gate.report.reservation_id is not None)
    report["budget"] = gate.report.model_dump(mode="json")
    return report
