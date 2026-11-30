"""Provider telemetry transport helpers; model-generated JSON is never usage evidence."""

import asyncio
import hashlib
import json

from career_intelligence.providers.contracts import (
    InvalidProviderOutputError,
    OutputLimitError,
    ProviderFailed,
    ProviderResponse,
    ProviderTimedOut,
)
from career_intelligence.shared.json import reject_constant, unique_object
from career_intelligence.shared.provider_usage import MAX_REPORTED_TOKENS, ProviderUsage


def reported_usage(value) -> ProviderUsage | None:
    usage = None
    if isinstance(value, asyncio.CancelledError):
        usage = getattr(value, "provider_usage", None)
    elif isinstance(
        value,
        (
            ProviderResponse,
            InvalidProviderOutputError,
            OutputLimitError,
            ProviderTimedOut,
            ProviderFailed,
        ),
    ):
        usage = value.usage
    if isinstance(usage, ProviderUsage):
        # Recheck even typed input: model_copy can bypass Pydantic validation.
        try:
            return ProviderUsage.model_validate(usage.model_dump())
        except ValueError:
            return None
    return None


def ollama_usage(payload: bytes) -> ProviderUsage:
    digest = hashlib.sha256(payload).hexdigest()
    try:
        data = json.loads(payload, object_pairs_hook=unique_object, parse_constant=reject_constant)
        if not isinstance(data, dict) or data.get("done") is not True:
            raise ValueError
        counts = [data.get("prompt_eval_count"), data.get("eval_count")]
        if any(
            value is not None and (type(value) is not int or not 0 <= value <= MAX_REPORTED_TOKENS)
            for value in counts
        ):
            raise ValueError
    except (ValueError, TypeError, RecursionError, UnicodeError):
        return ProviderUsage(status="invalid", response_sha256=digest)
    known = sum(value is not None for value in counts)
    return ProviderUsage(
        status="complete" if known == 2 else "partial" if known else "missing",
        input_tokens=counts[0],
        output_tokens=counts[1],
        response_sha256=digest,
    )
