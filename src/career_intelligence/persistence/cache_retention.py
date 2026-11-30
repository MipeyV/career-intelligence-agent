"""Keyset-bounded cache pruning; source history and the budget ledger are untouched."""

import re
import sqlite3
from contextlib import nullcontext
from pathlib import Path

from sqlalchemy import func, inspect, select
from sqlalchemy.exc import SQLAlchemyError

from career_intelligence.persistence.sqlite import (
    StorageError,
    _check_schema,
    _engine,
    _writer_lock,
    extraction_cache,
    schema,
)
from career_intelligence.shared.cache_retention import (
    CachePruneReport,
    CachePruneRequest,
    retention_instant,
)
from career_intelligence.shared.validation import ConfigurationError


def _batch(connection, request):
    _check_schema(connection, allow_legacy=True)
    version = connection.scalar(select(schema.c.version))
    present = "extraction_cache" in inspect(connection).get_table_names()
    if version == 3 and not present:
        return [], False
    if not present or version == 3:
        raise StorageError("Extraction cache schema is incomplete")
    c = extraction_cache.c
    # Read bounded scalar metadata only, never identity JSON or response text.
    statement = select(
        func.substr(c.cache_key, 1, 65),
        func.length(c.cache_key),
        func.substr(c.stored_at, 1, 41),
        func.length(c.stored_at),
    )
    if request.after_key is not None:
        statement = statement.where(c.cache_key > request.after_key)
    rows = connection.execute(statement.order_by(c.cache_key).limit(request.batch_size + 1)).all()
    batch = []
    for key, key_length, stamp, stamp_length in rows[: request.batch_size]:
        if not isinstance(key, str) or key_length != 64 or not re.fullmatch(r"[a-f0-9]{64}", key):
            raise StorageError("Extraction cache retention metadata is invalid")
        if not isinstance(stamp, str) or not 0 < stamp_length <= 40:
            raise StorageError("Extraction cache retention metadata is invalid")
        try:
            instant = retention_instant(stamp)
            if instant.isoformat() != stamp:
                raise ValueError
        except (ValueError, OverflowError):
            raise StorageError("Extraction cache retention timestamp is invalid") from None
        batch.append((key, instant))
    return batch, len(rows) > request.batch_size


def prune_extractions(path: Path, request: CachePruneRequest) -> CachePruneReport:
    """Preview or atomically delete one current batch, without migration or inference."""
    try:
        request = CachePruneRequest.model_validate(request.model_dump(warnings=False))
    except (ValueError, TypeError, AttributeError):
        raise ConfigurationError("Invalid cache retention arguments") from None
    path = path.resolve()
    if not path.is_file():
        raise StorageError("Extraction cache database does not exist")
    try:
        lock = _writer_lock(path.with_name(path.name + ".lock")) if request.apply else nullcontext()
        with lock:
            if not path.is_file():
                raise StorageError("Extraction cache database does not exist")
            engine = _engine(path, readonly=not request.apply)
            try:
                with engine.begin() as connection:
                    batch, has_more = _batch(connection, request)
                    cutoff = retention_instant(request.before)
                    eligible = [key for key, stamp in batch if stamp < cutoff]
                    report = CachePruneReport(
                        mode="applied" if request.apply else "dry_run",
                        before=request.before,
                        batch_size=request.batch_size,
                        after_key=request.after_key,
                        scanned=len(batch),
                        eligible=len(eligible),
                        deleted=len(eligible) if request.apply else 0,
                        has_more=has_more,
                        next_cursor=batch[-1][0] if has_more else None,
                    )
                    if request.apply and eligible:
                        deleted = connection.execute(
                            extraction_cache.delete().where(
                                extraction_cache.c.cache_key.in_(eligible)
                            )
                        ).rowcount
                        if deleted != len(eligible):
                            raise StorageError("Extraction cache changed during retention")
                return report
            finally:
                engine.dispose()
    except (SQLAlchemyError, sqlite3.Error, OSError, ValueError, TypeError):
        raise StorageError("Cannot prune extraction cache") from None
