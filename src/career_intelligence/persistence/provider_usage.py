"""Bounded scalar storage and SQL aggregation of provider-reported observations."""

from sqlalchemy import and_, case, func, or_, select

from career_intelligence.persistence.sqlite import StorageError
from career_intelligence.persistence.sqlite import inference_reservations as reservations
from career_intelligence.shared.provider_usage import MAX_REPORTED_TOKENS, ProviderUsage


def usage_values(usage: ProviderUsage | None) -> dict:
    usage = ProviderUsage.model_validate(usage.model_dump()) if usage is not None else None
    return {
        "usage_status": usage.status if usage else None,
        "usage_input_tokens": usage.input_tokens if usage else None,
        "usage_output_tokens": usage.output_tokens if usage else None,
        "usage_response_sha256": usage.response_sha256 if usage else None,
        "usage_source": usage.source if usage else None,
        "usage_schema_version": usage.schema_version if usage else None,
    }


def usage_from_row(row) -> ProviderUsage | None:
    if row["usage_status"] is None:
        if any(value is not None for key, value in row.items() if key.startswith("usage_")):
            raise StorageError("Inference usage metadata is incomplete")
        return None
    return ProviderUsage(
        status=row["usage_status"],
        input_tokens=row["usage_input_tokens"],
        output_tokens=row["usage_output_tokens"],
        response_sha256=row["usage_response_sha256"],
        source=row["usage_source"],
        schema_version=row["usage_schema_version"],
    )


def usage_totals(connection, window_id: str, calls: int) -> dict:
    c = reservations.c
    known_input = c.usage_input_tokens.is_not(None)
    known_output = c.usage_output_tokens.is_not(None)
    observed = c.usage_status.is_not(None)

    def valid_count(column):
        return or_(
            column.is_(None),
            and_(func.typeof(column) == "integer", column >= 0, column <= MAX_REPORTED_TOKENS),
        )

    valid_observation = and_(
        observed,
        c.status.in_(["returned", "failed", "cancelled"]),
        c.usage_source == "ollama_api_chat",
        func.typeof(c.usage_schema_version) == "integer",
        c.usage_schema_version == 1,
        func.typeof(c.usage_response_sha256) == "text",
        func.length(c.usage_response_sha256) == 64,
        ~c.usage_response_sha256.bool_op("GLOB")("*[^0-9a-f]*"),
        valid_count(c.usage_input_tokens),
        valid_count(c.usage_output_tokens),
        or_(
            and_(c.usage_status == "complete", known_input, known_output),
            and_(c.usage_status == "partial", known_input != known_output),
            and_(c.usage_status.in_(["missing", "invalid"]), ~known_input, ~known_output),
        ),
    )
    unobserved = and_(
        ~observed,
        c.usage_input_tokens.is_(None),
        c.usage_output_tokens.is_(None),
        c.usage_response_sha256.is_(None),
        c.usage_source.is_(None),
        c.usage_schema_version.is_(None),
    )
    valid = func.coalesce(or_(unobserved, valid_observation), False)
    if connection.scalar(select(c.id).where(c.window_id == window_id, ~valid).limit(1)):
        raise StorageError("Inference usage failed integrity checks")

    def count(condition):
        return func.coalesce(func.sum(case((condition, 1), else_=0)), 0)

    row = connection.execute(
        select(
            func.sum(c.usage_input_tokens),
            func.sum(c.usage_output_tokens),
            count(known_input),
            count(known_output),
            count(observed),
            count(c.usage_status == "invalid"),
            count(c.usage_output_tokens > c.output_tokens),
        ).where(c.window_id == window_id)
    ).one()
    inputs, outputs, input_known, output_known, observations, invalid, over_cap = row
    return {
        "provider_reported_input_tokens": inputs if calls and input_known == calls else None,
        "provider_reported_output_tokens": outputs if calls and output_known == calls else None,
        "known_input_tokens_subtotal": inputs,
        "known_output_tokens_subtotal": outputs,
        "input_known_reservations": input_known,
        "output_known_reservations": output_known,
        "observed_usage_reservations": observations,
        "invalid_usage_reservations": invalid,
        "output_cap_exceeded_reservations": over_cap,
    }
