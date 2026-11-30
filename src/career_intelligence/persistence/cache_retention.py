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
    matching_proposal_cache,
    schema,
)
from career_intelligence.shared.cache_retention import (
    CachePruneReport,
    CachePruneRequest,
    MatchingCachePruneReport,
    retention_instant,
)
from career_intelligence.shared.validation import ConfigurationError


def _batch(connection, request, table, legacy_versions, label):
    _check_schema(connection, allow_legacy=True)
    version = connection.scalar(select(schema.c.version))
    present = table.name in inspect(connection).get_table_names()
    if version in legacy_versions and not present:
        return [], False
    if not present or version in legacy_versions:
        raise StorageError(f"{label} schema is incomplete")
    c = table.c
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
            raise StorageError(f"{label} retention metadata is invalid")
        if not isinstance(stamp, str) or not 0 < stamp_length <= 40:
            raise StorageError(f"{label} retention metadata is invalid")
        try:
            instant = retention_instant(stamp)
            if instant.isoformat() != stamp:
                raise ValueError
        except (ValueError, OverflowError):
            raise StorageError(f"{label} retention timestamp is invalid") from None
        batch.append((key, instant))
    return batch, len(rows) > request.batch_size


def prune_extractions(path: Path, request: CachePruneRequest) -> CachePruneReport:
    """Preview or atomically delete one current batch, without migration or inference."""
    return _prune(path, request, matching=False)


def prune_matching_proposals(path: Path, request: CachePruneRequest) -> MatchingCachePruneReport:
    """Explicitly select private proposals; never delete extraction or budget records."""
    return _prune(path, request, matching=True)


def _prune(path: Path, request: CachePruneRequest, *, matching: bool):
    # Selection is internal and fixed; no arbitrary SQL identifier comes from CLI/data.
    table = matching_proposal_cache if matching else extraction_cache
    legacy_versions = (3, 4, 5, 6) if matching else (3,)
    label = "Matching proposal cache" if matching else "Extraction cache"
    report_type = MatchingCachePruneReport if matching else CachePruneReport
    try:
        request = CachePruneRequest.model_validate(request.model_dump(warnings=False))
    except (ValueError, TypeError, AttributeError):
        raise ConfigurationError("Invalid cache retention arguments") from None
    path = path.resolve()
    if not path.is_file():
        raise StorageError(f"{label} database does not exist")
    try:
        lock = _writer_lock(path.with_name(path.name + ".lock")) if request.apply else nullcontext()
        with lock:
            if not path.is_file():
                raise StorageError(f"{label} database does not exist")
            engine = _engine(path, readonly=not request.apply)
            try:
                with engine.begin() as connection:
                    batch, has_more = _batch(connection, request, table, legacy_versions, label)
                    cutoff = retention_instant(request.before)
                    eligible = [key for key, stamp in batch if stamp < cutoff]
                    report = report_type(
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
                            table.delete().where(table.c.cache_key.in_(eligible))
                        ).rowcount
                        if deleted != len(eligible):
                            raise StorageError(f"{label} changed during retention")
                return report
            finally:
                engine.dispose()
    except (SQLAlchemyError, sqlite3.Error, OSError, ValueError, TypeError):
        raise StorageError(f"Cannot prune {label.lower()}") from None
