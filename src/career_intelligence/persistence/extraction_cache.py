"""Bounded, transactional storage for explicitly requested derived extractions."""

import hashlib
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import LargeBinary, cast, func, inspect, select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.exc import SQLAlchemyError

from career_intelligence.persistence.sqlite import (
    StorageError,
    Store,
    _check_schema,
    _engine,
    _timestamp,
    extraction_cache,
    revisions,
    schema,
)
from career_intelligence.shared.analysis_cache import ExtractionCacheIdentity

MAX_RESPONSE_BYTES = 1_048_576


class InvalidCacheEntry(StorageError):
    """A cache record failed integrity checks and must not reach a provider."""


def load_extraction(path: Path, identity: ExtractionCacheIdentity) -> str | None:
    if not path.is_file():
        raise StorageError("Extraction cache database does not exist")
    engine = _engine(path.resolve(), readonly=True)
    try:
        with engine.connect() as connection:
            _check_schema(connection, allow_legacy=True)
            if "extraction_cache" not in inspect(connection).get_table_names():
                if connection.scalar(select(schema.c.version)) == 3:
                    return None
                raise StorageError("Extraction cache schema is incomplete")
            if connection.scalar(select(schema.c.version)) == 3:
                raise StorageError("Extraction cache schema is incomplete")
            # Bound the database read before retrieving possibly damaged response text.
            row = connection.execute(
                select(
                    func.length(cast(extraction_cache.c.identity, LargeBinary)),
                    func.length(cast(extraction_cache.c.response, LargeBinary)),
                    func.length(extraction_cache.c.response_sha256),
                    extraction_cache.c.job_id == identity.job_id,
                    extraction_cache.c.revision == identity.revision,
                ).where(extraction_cache.c.cache_key == identity.key)
            ).first()
            if row is None:
                return None
            if (
                not 0 < row[0] <= 65_536
                or not 0 < row[1] <= MAX_RESPONSE_BYTES
                or row[2] != 64
                or not row[3]
                or not row[4]
            ):
                raise InvalidCacheEntry("Cached extraction failed integrity checks")
            record = (
                connection.execute(
                    select(
                        extraction_cache.c.identity,
                        extraction_cache.c.response,
                        extraction_cache.c.response_sha256,
                    ).where(extraction_cache.c.cache_key == identity.key)
                )
                .mappings()
                .one()
            )
            response = record["response"]
            if (
                record["identity"] != identity.model_dump(mode="json")
                or not isinstance(response, str)
                or hashlib.sha256(response.encode()).hexdigest() != record["response_sha256"]
            ):
                raise InvalidCacheEntry("Cached extraction failed integrity checks")
            return response
    except (ValueError, TypeError, RecursionError):
        raise InvalidCacheEntry("Cached extraction failed integrity checks") from None
    except (SQLAlchemyError, sqlite3.Error, OSError, UnicodeError):
        raise StorageError("Cannot read extraction cache") from None
    finally:
        engine.dispose()


def save_extraction(
    path: Path,
    identity: ExtractionCacheIdentity,
    response: str,
    *,
    refresh: bool = False,
    stored_at: datetime | None = None,
) -> str:
    """Save a caller-validated success; default first success wins, refresh replaces it."""
    if not path.is_file():
        raise StorageError("Extraction cache database does not exist")
    if not isinstance(response, str) or not 0 < len(response.encode()) <= MAX_RESPONSE_BYTES:
        raise StorageError("Extraction cache response exceeds its byte limit")
    try:
        # Never hold a database writer lock during provider execution or recovery.
        with Store(path, recover_collection=False) as store, store.engine.begin() as connection:
            fingerprint = connection.scalar(
                select(revisions.c.fingerprint).where(
                    revisions.c.job_id == identity.job_id, revisions.c.number == identity.revision
                )
            )
            if fingerprint != identity.revision_fingerprint:
                raise StorageError("Extraction cache does not match the stored revision")
            values = {
                "cache_key": identity.key,
                "job_id": identity.job_id,
                "revision": identity.revision,
                "identity": identity.model_dump(mode="json"),
                "response": response,
                "response_sha256": hashlib.sha256(response.encode()).hexdigest(),
                "stored_at": _timestamp(stored_at or datetime.now(UTC)),
            }
            statement = insert(extraction_cache).values(**values)
            statement = (
                statement.on_conflict_do_update(index_elements=["cache_key"], set_=values)
                if refresh
                else statement.on_conflict_do_nothing(index_elements=["cache_key"])
            )
            changed = connection.execute(statement).rowcount
            return "refreshed" if refresh else "stored" if changed else "existing"
    except (SQLAlchemyError, sqlite3.Error, OSError, UnicodeError):
        raise StorageError("Cannot write extraction cache") from None
