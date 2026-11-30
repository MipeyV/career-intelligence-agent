"""Atomic conservative reservations shared across configured local model invocations."""

import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from sqlalchemy import func, inspect, select
from sqlalchemy.exc import SQLAlchemyError

from career_intelligence.config import InferenceBudgetPolicy
from career_intelligence.persistence.sqlite import (
    INFERENCE_TABLES,
    StorageError,
    Store,
    _check_schema,
    _engine,
    _timestamp,
    inference_reservations,
    inference_windows,
    schema,
)
from career_intelligence.shared.hashing import canonical_hash
from career_intelligence.shared.inference_budget import BudgetCharge, BudgetUsage


def _usage(connection, row, policy: InferenceBudgetPolicy) -> BudgetUsage:
    policy_hash = canonical_hash(policy.model_dump(mode="json"))
    stored = policy
    calls, tokens = 0, 0
    if row is not None:
        stored = InferenceBudgetPolicy.model_validate(
            {
                "schema_version": 1,
                "window_id": row["id"],
                "max_calls": row["max_calls"],
                "max_reserved_output_tokens": row["max_reserved_output_tokens"],
            }
        )
        if canonical_hash(stored.model_dump(mode="json")) != row["policy_sha256"]:
            raise StorageError("Inference budget policy failed integrity checks")
        calls, tokens = connection.execute(
            select(
                func.count(), func.coalesce(func.sum(inference_reservations.c.output_tokens), 0)
            ).where(inference_reservations.c.window_id == policy.window_id)
        ).one()
        if calls > stored.max_calls or tokens > stored.max_reserved_output_tokens:
            raise StorageError("Inference budget ledger exceeds its recorded policy")
    return BudgetUsage(
        window_id=policy.window_id,
        policy_sha256=row["policy_sha256"] if row else policy_hash,
        max_calls=stored.max_calls,
        max_reserved_output_tokens=stored.max_reserved_output_tokens,
        calls_reserved=calls,
        output_tokens_reserved=tokens,
        status="not_started"
        if row is None
        else "policy_mismatch"
        if row["policy_sha256"] != policy_hash
        else "active",
    )


def read_budget(path: Path, policy: InferenceBudgetPolicy) -> BudgetUsage:
    if not path.is_file():
        return _usage(None, None, policy)
    engine = _engine(path.resolve(), readonly=True)
    try:
        with engine.connect() as connection:
            _check_schema(connection, allow_legacy=True)
            tables = set(inspect(connection).get_table_names())
            present = tables & {table.name for table in INFERENCE_TABLES}
            if connection.scalar(select(schema.c.version)) in (3, 4):
                if present:
                    raise StorageError("Inference budget schema is incomplete")
                return _usage(None, None, policy)
            if present != {table.name for table in INFERENCE_TABLES}:
                raise StorageError("Inference budget schema is incomplete")
            row = (
                connection.execute(
                    select(inference_windows).where(inference_windows.c.id == policy.window_id)
                )
                .mappings()
                .first()
            )
            return _usage(connection, row, policy)
    except (SQLAlchemyError, sqlite3.Error, OSError, ValueError, TypeError):
        raise StorageError("Cannot read inference budget") from None
    finally:
        engine.dispose()


def reserve_budget(
    path: Path,
    policy: InferenceBudgetPolicy,
    charge: BudgetCharge,
    *,
    reserved_at: datetime | None = None,
) -> tuple[str | None, str | None, BudgetUsage]:
    """Commit the policy and reservation before the caller can start any inference."""
    if not path.is_file():
        raise StorageError("Inference budget database does not exist")
    try:
        policy = InferenceBudgetPolicy.model_validate(policy.model_dump())
        charge = BudgetCharge.model_validate(charge.model_dump())
        stamp = _timestamp(reserved_at or datetime.now(UTC))
        with Store(path, recover_collection=False) as store, store.engine.begin() as connection:
            row = (
                connection.execute(
                    select(inference_windows).where(inference_windows.c.id == policy.window_id)
                )
                .mappings()
                .first()
            )
            if row is None:
                connection.execute(
                    inference_windows.insert().values(
                        id=policy.window_id,
                        policy_sha256=canonical_hash(policy.model_dump(mode="json")),
                        max_calls=policy.max_calls,
                        max_reserved_output_tokens=policy.max_reserved_output_tokens,
                    )
                )
                row = (
                    connection.execute(
                        select(inference_windows).where(inference_windows.c.id == policy.window_id)
                    )
                    .mappings()
                    .one()
                )
            usage = _usage(connection, row, policy)
            reason, reservation = None, None
            if usage.status == "policy_mismatch":
                reason = "policy_mismatch"
            elif usage.calls_reserved >= usage.max_calls:
                reason = "call_limit"
            elif (
                usage.output_tokens_reserved + charge.output_tokens
                > usage.max_reserved_output_tokens
            ):
                reason = "output_limit"
            else:
                reservation = str(uuid4())
                connection.execute(
                    inference_reservations.insert().values(
                        id=reservation,
                        window_id=policy.window_id,
                        kind=charge.kind,
                        request_sha256=charge.request_sha256,
                        output_tokens=charge.output_tokens,
                        status="reserved",
                        reserved_at=stamp,
                    )
                )
                usage = _usage(connection, row, policy)
        return reservation, reason, usage
    except (SQLAlchemyError, sqlite3.Error, OSError, ValueError, TypeError):
        raise StorageError("Cannot reserve inference budget") from None


def finish_reservation(
    path: Path,
    window_id: str,
    reservation_id: str,
    outcome: str,
    *,
    finished_at: datetime | None = None,
) -> None:
    if outcome not in {"returned", "failed", "cancelled"} or not path.is_file():
        raise StorageError("Invalid inference reservation completion")
    try:
        stamp = _timestamp(finished_at or datetime.now(UTC))
        with Store(path, recover_collection=False) as store, store.engine.begin() as connection:
            statement = select(inference_reservations.c.status).where(
                inference_reservations.c.id == reservation_id,
                inference_reservations.c.window_id == window_id,
            )
            status = connection.scalar(statement)
            if status == outcome:
                return
            if status != "reserved":
                raise StorageError("Inference reservation is missing or already completed")
            connection.execute(
                inference_reservations.update()
                .where(
                    inference_reservations.c.id == reservation_id,
                    inference_reservations.c.window_id == window_id,
                )
                .values(status=outcome, finished_at=stamp)
            )
    except (SQLAlchemyError, sqlite3.Error, OSError, ValueError, TypeError):
        raise StorageError("Cannot record inference completion") from None
