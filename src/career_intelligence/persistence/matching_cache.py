"""Bounded private matching-proposal storage; never a trusted review."""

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
    matching_proposal_cache,
    revisions,
    schema,
)
from career_intelligence.shared.analysis_cache import MatchingCacheIdentity

MAX_RESPONSE_BYTES = 1_048_576


class InvalidMatchingCacheEntry(StorageError):
    """A cache record failed integrity checks and must not reach a provider."""


def load_proposal(path: Path, identity: MatchingCacheIdentity) -> str | None:
    try:
        identity = MatchingCacheIdentity.model_validate(identity.model_dump(warnings=False))
    except (ValueError, TypeError, AttributeError):
        raise InvalidMatchingCacheEntry("Invalid matching cache identity") from None
    if not path.is_file():
        raise StorageError("Matching proposal cache database does not exist")
    engine = _engine(path.resolve(), readonly=True)
    try:
        with engine.connect() as connection:
            _check_schema(connection, allow_legacy=True)
            version = connection.scalar(select(schema.c.version))
            present = "matching_proposal_cache" in inspect(connection).get_table_names()
            if version in (3, 4, 5, 6):
                if present:
                    raise StorageError("Matching proposal cache schema is incomplete")
                return None
            if not present:
                raise StorageError("Matching proposal cache schema is incomplete")
            # Bound the database read before retrieving possibly damaged response text.
            row = connection.execute(
                select(
                    func.length(cast(matching_proposal_cache.c.identity, LargeBinary)),
                    func.length(cast(matching_proposal_cache.c.response, LargeBinary)),
                    func.length(matching_proposal_cache.c.response_sha256),
                    matching_proposal_cache.c.job_id == identity.job_id,
                    matching_proposal_cache.c.revision == identity.revision,
                ).where(matching_proposal_cache.c.cache_key == identity.key)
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
                raise InvalidMatchingCacheEntry("Cached matching proposal failed integrity checks")
            record = (
                connection.execute(
                    select(
                        matching_proposal_cache.c.identity,
                        matching_proposal_cache.c.response,
                        matching_proposal_cache.c.response_sha256,
                    ).where(matching_proposal_cache.c.cache_key == identity.key)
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
                raise InvalidMatchingCacheEntry("Cached matching proposal failed integrity checks")
            return response
    except (ValueError, TypeError, RecursionError):
        raise InvalidMatchingCacheEntry(
            "Cached matching proposal failed integrity checks"
        ) from None
    except (SQLAlchemyError, sqlite3.Error, OSError, UnicodeError):
        raise StorageError("Cannot read matching proposal cache") from None
    finally:
        engine.dispose()


def save_proposal(
    path: Path,
    identity: MatchingCacheIdentity,
    response: str,
    *,
    refresh: bool = False,
    stored_at: datetime | None = None,
) -> str:
    """Save a caller-validated success; default first success wins, refresh replaces it."""
    if not path.is_file():
        raise StorageError("Matching proposal cache database does not exist")
    if not isinstance(response, str) or not 0 < len(response.encode()) <= MAX_RESPONSE_BYTES:
        raise StorageError("Matching proposal cache response exceeds its byte limit")
    try:
        identity = MatchingCacheIdentity.model_validate(identity.model_dump(warnings=False))
        # Never hold a database writer lock during provider execution or recovery.
        with Store(path, recover_collection=False) as store, store.engine.begin() as connection:
            fingerprint = connection.scalar(
                select(revisions.c.fingerprint).where(
                    revisions.c.job_id == identity.job_id, revisions.c.number == identity.revision
                )
            )
            if fingerprint != identity.revision_fingerprint:
                raise StorageError("Matching proposal cache does not match the stored revision")
            values = {
                "cache_key": identity.key,
                "job_id": identity.job_id,
                "revision": identity.revision,
                "identity": identity.model_dump(mode="json"),
                "response": response,
                "response_sha256": hashlib.sha256(response.encode()).hexdigest(),
                "stored_at": _timestamp(stored_at or datetime.now(UTC)),
            }
            statement = insert(matching_proposal_cache).values(**values)
            statement = (
                statement.on_conflict_do_update(index_elements=["cache_key"], set_=values)
                if refresh
                else statement.on_conflict_do_nothing(index_elements=["cache_key"])
            )
            changed = connection.execute(statement).rowcount
            return "refreshed" if refresh else "stored" if changed else "existing"
    except (
        SQLAlchemyError,
        sqlite3.Error,
        OSError,
        UnicodeError,
        ValueError,
        TypeError,
        AttributeError,
    ):
        raise StorageError("Cannot write matching proposal cache") from None
