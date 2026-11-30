"""Versioned SQLite storage with per-source transactions and an OS writer lock."""

import hashlib
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from uuid import uuid4

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Column,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    UniqueConstraint,
    create_engine,
    event,
    func,
    inspect,
    select,
)
from sqlalchemy.exc import SQLAlchemyError

from career_intelligence.analysis.filtering import configuration_hash, evaluate
from career_intelligence.collection.models import CollectionPreview, Posting
from career_intelligence.config import CandidateProfile, FilterPolicy, ReconciliationPolicy

metadata = MetaData()
schema = Table("schema_version", metadata, Column("version", Integer, primary_key=True))
runs = Table(
    "collection_runs",
    metadata,
    Column("id", String, primary_key=True),
    Column("started_at", String, nullable=False),
    Column("status", String, nullable=False),
)
source_runs = Table(
    "source_runs",
    metadata,
    Column("id", String, primary_key=True),
    Column("run_id", ForeignKey("collection_runs.id"), nullable=False),
    Column("snapshot_key", String, nullable=False, unique=True),
    Column("source_key", String, nullable=False),
    Column("scope_key", String, nullable=False),
    Column("status", String, nullable=False),
    Column("details", JSON, nullable=False),
)
jobs = Table(
    "jobs",
    metadata,
    Column("id", String, primary_key=True),
    Column("company_key", String, nullable=False),
    Column("first_seen", String, nullable=False),
    Column("last_seen", String, nullable=False),
    Column("revision", Integer, nullable=False),
)
aliases = Table(
    "source_postings",
    metadata,
    Column("id", String, primary_key=True),
    Column("job_id", ForeignKey("jobs.id"), nullable=False),
    Column("provider", String, nullable=False),
    Column("scope", String, nullable=False),
    Column("post_id", String, nullable=False),
    Column("canonical_url", String, index=True),
    Column("fingerprint", String, nullable=False),
    Column("last_seen", String, nullable=False),
    UniqueConstraint("provider", "scope", "post_id"),
)
revisions = Table(
    "job_revisions",
    metadata,
    Column("job_id", ForeignKey("jobs.id"), primary_key=True),
    Column("number", Integer, primary_key=True),
    Column("fingerprint", String, nullable=False),
    Column("payload", JSON, nullable=False),
    Column("raw_record", JSON, nullable=False),
    Column("source_run_id", ForeignKey("source_runs.id"), nullable=False),
)
collisions = Table(
    "identity_collisions",
    metadata,
    Column("alias_id", ForeignKey("source_postings.id"), primary_key=True),
    Column("candidate_job_ids", JSON, nullable=False),
)
changes = Table(
    "change_events",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("event_key", String, nullable=False, unique=True),
    Column("run_id", ForeignKey("collection_runs.id"), nullable=False),
    Column("source_run_id", ForeignKey("source_runs.id"), nullable=False),
    Column("job_id", ForeignKey("jobs.id"), nullable=False),
    Column("alias_id", ForeignKey("source_postings.id")),
    Column("kind", String, nullable=False),
    Column("observed_at", String, nullable=False),
    Column("revision", Integer),
    Column("fields", JSON, nullable=False),
)
presence = Table(
    "source_presence",
    metadata,
    Column("alias_id", ForeignKey("source_postings.id"), primary_key=True),
    Column("source_key", String, nullable=False),
    Column("state", String, nullable=False),
    Column("misses", Integer, nullable=False),
    Column("absent_since", String),
    Column("checked_at", String, nullable=False),
)
scopes = Table(
    "reconciliation_scopes",
    metadata,
    Column("source_key", String, primary_key=True),
    Column("scope_key", String, primary_key=True),
    Column("checked_at", String, nullable=False),
    Column("total", Integer, nullable=False),
    Column("anomaly_signature", String),
    Column("policy_hash", String, nullable=False),
)
LIFECYCLE_TABLES = (changes, presence, scopes)
filter_decisions = Table(
    "filter_decisions",
    metadata,
    Column("job_id", String, primary_key=True),
    Column("revision", Integer, primary_key=True),
    Column("config_hash", String, primary_key=True),
    Column("decision", String, nullable=False),
    Column("location_rank", Integer),
    Column("details", JSON, nullable=False),
    Column("evaluated_at", String, nullable=False),
    ForeignKeyConstraint(["job_id", "revision"], ["job_revisions.job_id", "job_revisions.number"]),
)
extraction_cache = Table(
    "extraction_cache",
    metadata,
    Column("cache_key", String, primary_key=True),
    Column("job_id", String, nullable=False),
    Column("revision", Integer, nullable=False),
    Column("identity", JSON, nullable=False),
    Column("response", Text, nullable=False),
    Column("response_sha256", String, nullable=False),
    Column("stored_at", String, nullable=False),
    ForeignKeyConstraint(["job_id", "revision"], ["job_revisions.job_id", "job_revisions.number"]),
)
matching_proposal_cache = Table(
    "matching_proposal_cache",
    metadata,
    Column("cache_key", String, primary_key=True),
    Column("job_id", String, nullable=False),
    Column("revision", Integer, nullable=False),
    Column("identity", JSON, nullable=False),
    Column("response", Text, nullable=False),
    Column("response_sha256", String, nullable=False),
    Column("stored_at", String, nullable=False),
    ForeignKeyConstraint(["job_id", "revision"], ["job_revisions.job_id", "job_revisions.number"]),
)
inference_windows = Table(
    "inference_windows",
    metadata,
    Column("id", String, primary_key=True),
    Column("policy_sha256", String, nullable=False),
    Column("max_calls", Integer, nullable=False),
    Column("max_reserved_output_tokens", Integer, nullable=False),
    CheckConstraint("max_calls >= 0 AND max_calls <= 1000000"),
    CheckConstraint(
        "max_reserved_output_tokens >= 0 AND max_reserved_output_tokens <= 1000000000000"
    ),
)
inference_reservations = Table(
    "inference_reservations",
    metadata,
    Column("id", String, primary_key=True),
    Column("window_id", ForeignKey("inference_windows.id"), nullable=False, index=True),
    Column("kind", String, nullable=False),
    Column("request_sha256", String, nullable=False),
    Column("output_tokens", Integer, nullable=False),
    Column("status", String, nullable=False),
    Column("reserved_at", String, nullable=False),
    Column("finished_at", String),
    Column("usage_status", String),
    Column("usage_input_tokens", Integer),
    Column("usage_output_tokens", Integer),
    Column("usage_response_sha256", String),
    Column("usage_source", String),
    Column("usage_schema_version", Integer),
    CheckConstraint("output_tokens >= 1 AND output_tokens <= 32768"),
    CheckConstraint("kind IN ('extraction', 'matching')"),
    CheckConstraint("status IN ('reserved', 'returned', 'failed', 'cancelled')"),
)
INFERENCE_TABLES = (inference_windows, inference_reservations)
USAGE_COLUMNS = (
    ("usage_status", "VARCHAR"),
    ("usage_input_tokens", "INTEGER"),
    ("usage_output_tokens", "INTEGER"),
    ("usage_response_sha256", "VARCHAR"),
    ("usage_source", "VARCHAR"),
    ("usage_schema_version", "INTEGER"),
)
SCHEMA_VERSION = 7


class StorageError(RuntimeError):
    """A safe operational diagnostic without SQL parameters or job content."""


def canonical_url(url: str | None) -> str | None:
    if url is None:
        return None
    parts = urlsplit(url)
    query = [
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if not key.lower().startswith("utm_") and key.lower() not in {"gh_src", "gclid", "fbclid"}
    ]
    return urlunsplit(
        (parts.scheme.lower(), parts.netloc.lower(), parts.path, urlencode(query), "")
    )


def _digest(value: object) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode()).hexdigest()


def fingerprint(post: Posting) -> str:
    payload = post.model_dump(
        mode="json",
        exclude={
            "source_provider",
            "source_scope",
            "source_post_id",
            "observed_at",
            "source_updated_at",
            "source_url",
            "source_status",
        },
    )
    payload["official_application_url"] = canonical_url(post.official_application_url)
    for key in (
        "technical_skills",
        "academic_requirements",
        "language_requirements",
        "required_qualifications",
        "preferred_qualifications",
    ):
        if payload[key] is not None:
            payload[key] = sorted(payload[key])
    return _digest({"normalization_version": 1, "payload": payload})


def _timestamp(value: datetime) -> str:
    if value.tzinfo is None:
        raise StorageError("Collection timestamps must include a timezone")
    return value.astimezone(UTC).isoformat()


@contextmanager
def _writer_lock(path: Path):
    with path.open("a+b") as stream:
        stream.seek(0, 2)
        if not stream.tell():
            stream.write(b"0")
            stream.flush()
        stream.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise StorageError("Another collection writer is using this database") from None
        try:
            yield
        finally:
            stream.seek(0)
            if os.name == "nt":
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def _engine(path: Path, *, readonly: bool = False):
    def connect():
        connection = sqlite3.connect(
            path.as_uri() + "?mode=ro" if readonly else str(path),
            uri=readonly,
            timeout=0,
            isolation_level=None,
        )
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    engine = create_engine("sqlite://", creator=connect)

    @event.listens_for(engine, "begin")
    def begin(connection):
        connection.exec_driver_sql("BEGIN")

    return engine


def _check_schema(connection, *, allow_legacy: bool = False):
    versions = list(connection.scalars(select(schema.c.version)))
    if versions != [SCHEMA_VERSION] and not (allow_legacy and versions in ([3], [4], [5], [6])):
        raise StorageError("Unsupported database schema version")


class Store:
    def __init__(self, path: Path, *, recover_collection: bool = True):
        self.path = path.resolve()
        self.engine = None
        self.recover_collection = recover_collection

    def __enter__(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.lock = _writer_lock(self.path.with_name(self.path.name + ".lock"))
            self.lock.__enter__()
        except OSError:
            raise StorageError("Cannot acquire database writer lock") from None
        try:
            self.engine = _engine(self.path)
            with self.engine.begin() as connection:
                tables = inspect(connection).get_table_names()
                if tables:
                    if "schema_version" not in tables:
                        raise StorageError("Existing database has no recognized schema version")
                    version = list(connection.scalars(select(schema.c.version)))
                    if version == [1]:
                        # Migration 2 adds lifecycle history without changing existing evidence.
                        for table in LIFECYCLE_TABLES:
                            table.create(connection)
                        connection.execute(schema.update().values(version=2))
                        version = [2]
                        tables = inspect(connection).get_table_names()
                    if version == [2]:
                        filter_decisions.create(connection)
                        connection.execute(schema.update().values(version=3))
                        version = [3]
                    if version == [3]:
                        extraction_cache.create(connection)
                        connection.execute(schema.update().values(version=4))
                        version = [4]
                    if version == [4]:
                        for table in INFERENCE_TABLES:
                            table.create(connection)
                        connection.execute(schema.update().values(version=5))
                        version = [5]
                    if version == [5]:
                        columns = {
                            column["name"]
                            for column in inspect(connection).get_columns("inference_reservations")
                        }
                        expected = {name for name, _ in USAGE_COLUMNS}
                        if columns & expected and not expected <= columns:
                            raise StorageError("Inference usage schema is incomplete")
                        if not columns & expected:
                            for name, sql_type in USAGE_COLUMNS:
                                connection.exec_driver_sql(
                                    "ALTER TABLE inference_reservations "
                                    f"ADD COLUMN {name} {sql_type}"
                                )
                        connection.execute(schema.update().values(version=6))
                        version = [6]
                    if version == [6]:
                        matching_proposal_cache.create(connection)
                        connection.execute(schema.update().values(version=SCHEMA_VERSION))
                        tables = inspect(connection).get_table_names()
                    _check_schema(connection)
                    if not set(metadata.tables).issubset(tables):
                        raise StorageError("Database schema is incomplete")
                else:
                    # Initial numbered migration, applied only to an empty database.
                    metadata.create_all(connection)
                    connection.execute(schema.insert().values(version=SCHEMA_VERSION))
                if self.recover_collection:
                    connection.execute(
                        runs.update().where(runs.c.status == "running").values(status="interrupted")
                    )
        except Exception:
            self.__exit__(None, None, None)
            raise
        return self

    def __exit__(self, *args):
        if self.engine is not None:
            self.engine.dispose()
        self.lock.__exit__(*args)

    def ingest(
        self,
        preview: CollectionPreview,
        policy: ReconciliationPolicy | None = None,
    ) -> dict:
        policy = policy or ReconciliationPolicy()
        run_id = str(uuid4())
        with self.engine.begin() as connection:
            connection.execute(
                runs.insert().values(
                    id=run_id,
                    started_at=datetime.now(UTC).isoformat(),
                    status="running",
                )
            )
        results = []
        for snapshot in preview.snapshots:
            details = snapshot.model_dump(mode="json")
            details["records"] = [
                {"post": post.model_dump(mode="json"), "raw": post.raw_record}
                for post in snapshot.records
            ]
            snapshot_key = _digest(
                {
                    "details": details,
                }
            )
            source_run_id = str(uuid4())
            try:
                with self.engine.begin() as connection:
                    previous = (
                        connection.execute(
                            select(source_runs).where(source_runs.c.snapshot_key == snapshot_key)
                        )
                        .mappings()
                        .first()
                    )
                    if previous and previous["status"] != "storage_failed":
                        results.append({"source_key": snapshot.source_key, "status": "replayed"})
                        continue
                    if previous:
                        connection.execute(
                            source_runs.delete().where(source_runs.c.id == previous["id"])
                        )
                    connection.execute(
                        source_runs.insert().values(
                            id=source_run_id,
                            run_id=run_id,
                            snapshot_key=snapshot_key,
                            source_key=snapshot.source_key,
                            scope_key=snapshot.scope_key,
                            status=snapshot.status,
                            details=details,
                        )
                    )
                    if snapshot.status == "failed" and snapshot.records:
                        raise StorageError("Failed snapshots cannot contain positive observations")
                    last_check = connection.scalar(
                        select(scopes.c.checked_at).where(
                            (scopes.c.source_key == snapshot.source_key)
                            & (scopes.c.scope_key == snapshot.scope_key)
                        )
                    )
                    stale = last_check and _timestamp(snapshot.started_at) < last_check
                    identities = set()
                    for post in snapshot.records:
                        identity = (post.source_provider, post.source_scope, post.source_post_id)
                        if identity in identities or snapshot.scope_key != (
                            f"{post.source_provider}:{post.source_scope}"
                        ):
                            raise StorageError("Inconsistent source snapshot identity")
                        identities.add(identity)
                        if not stale:
                            self._save_post(connection, post, source_run_id)
                    self._reconcile(connection, snapshot, source_run_id, policy)
                results.append({"source_key": snapshot.source_key, "status": snapshot.status})
            except (SQLAlchemyError, StorageError):
                with self.engine.begin() as connection:
                    connection.execute(
                        source_runs.delete().where(
                            (source_runs.c.snapshot_key == snapshot_key)
                            & (source_runs.c.status == "storage_failed")
                        )
                    )
                    connection.execute(
                        source_runs.insert().values(
                            id=source_run_id,
                            run_id=run_id,
                            snapshot_key=snapshot_key,
                            source_key=snapshot.source_key,
                            scope_key=snapshot.scope_key,
                            status="storage_failed",
                            details={"code": "source_transaction_failed"},
                        )
                    )
                    self._reconcile(
                        connection,
                        snapshot.model_copy(update={"status": "failed", "records": []}),
                        source_run_id,
                        policy,
                    )
                results.append({"source_key": snapshot.source_key, "status": "storage_failed"})
        status = "failed" if any(r["status"] == "storage_failed" for r in results) else "finished"
        with self.engine.begin() as connection:
            connection.execute(runs.update().where(runs.c.id == run_id).values(status=status))
            change_count = connection.scalar(
                select(func.count()).select_from(changes).where(changes.c.run_id == run_id)
            )
        return {
            "run_id": run_id,
            "status": status,
            "sources": results,
            "change_count": change_count,
        }

    def _save_post(self, connection, post: Posting, source_run_id: str):
        identity = (
            (aliases.c.provider == post.source_provider)
            & (aliases.c.scope == post.source_scope)
            & (aliases.c.post_id == post.source_post_id)
        )
        alias = connection.execute(select(aliases).where(identity)).mappings().first()
        seen = _timestamp(post.observed_at)
        digest = fingerprint(post)
        url = canonical_url(post.official_application_url)
        candidate_ids = set()
        if alias:
            job = (
                connection.execute(select(jobs).where(jobs.c.id == alias["job_id"]))
                .mappings()
                .one()
            )
            if job["company_key"] != post.company_key:
                raise StorageError("Source identity changed company")
            if seen < alias["last_seen"]:
                return  # An out-of-order observation cannot overwrite more recent facts.
        else:
            candidates = []
            if url:
                candidates = (
                    connection.execute(
                        select(aliases, jobs.c.company_key)
                        .join(jobs)
                        .where(aliases.c.canonical_url == url)
                    )
                    .mappings()
                    .all()
                )
            candidate_ids = {row["job_id"] for row in candidates}
            compatible = (
                candidates
                and len(candidate_ids) == 1
                and all(
                    row["company_key"] == post.company_key
                    and (row["provider"], row["scope"]) != (post.source_provider, post.source_scope)
                    for row in candidates
                )
            )
            job_id = next(iter(candidate_ids)) if compatible else str(uuid4())
            if not compatible:
                connection.execute(
                    jobs.insert().values(
                        id=job_id,
                        company_key=post.company_key,
                        first_seen=seen,
                        last_seen=seen,
                        revision=0,
                    )
                )
            job = connection.execute(select(jobs).where(jobs.c.id == job_id)).mappings().one()
            alias = {
                "id": str(uuid4()),
                "job_id": job_id,
                "provider": post.source_provider,
                "scope": post.source_scope,
                "post_id": post.source_post_id,
                "canonical_url": url,
                "fingerprint": digest,
                "last_seen": seen,
            }
            connection.execute(aliases.insert().values(**alias))
            if candidate_ids and not compatible:
                connection.execute(
                    collisions.insert().values(
                        alias_id=alias["id"],
                        candidate_job_ids=sorted(candidate_ids),
                    )
                )
            alias = dict(alias, fingerprint=None)
        current_digest = connection.scalar(
            select(revisions.c.fingerprint).where(
                (revisions.c.job_id == job["id"]) & (revisions.c.number == job["revision"])
            )
        )
        if alias["fingerprint"] != digest and current_digest != digest and seen >= job["last_seen"]:
            number = job["revision"] + 1
            previous_payload = (
                connection.scalar(
                    select(revisions.c.payload).where(
                        (revisions.c.job_id == job["id"]) & (revisions.c.number == job["revision"])
                    )
                )
                or {}
            )
            payload = post.model_dump(mode="json")
            differences = {
                key: {"before": previous_payload.get(key), "after": payload.get(key)}
                for key in payload
                if key
                not in {
                    "observed_at",
                    "source_updated_at",
                    "source_url",
                    "source_provider",
                    "source_scope",
                    "source_post_id",
                    "source_status",
                }
                and previous_payload.get(key) != payload.get(key)
            }
            connection.execute(
                revisions.insert().values(
                    job_id=job["id"],
                    number=number,
                    fingerprint=digest,
                    payload=post.model_dump(mode="json"),
                    raw_record=post.raw_record,
                    source_run_id=source_run_id,
                )
            )
            connection.execute(jobs.update().where(jobs.c.id == job["id"]).values(revision=number))
            self._emit(
                connection,
                source_run_id,
                job["id"],
                alias["id"],
                "new" if number == 1 else "updated",
                seen,
                differences,
                number,
            )
        connection.execute(
            jobs.update()
            .where(jobs.c.id == job["id"])
            .values(
                first_seen=min(job["first_seen"], seen),
                last_seen=max(job["last_seen"], seen),
            )
        )
        connection.execute(
            aliases.update()
            .where(aliases.c.id == alias["id"])
            .values(
                fingerprint=digest,
                last_seen=seen,
                canonical_url=url,
            )
        )

    def refilter(self, profile: CandidateProfile, policy: FilterPolicy) -> dict:
        config_hash = configuration_hash(profile, policy)
        counts = {"keep": 0, "review": 0, "exclude": 0}
        with self.engine.begin() as connection:
            rows = (
                connection.execute(
                    select(
                        jobs.c.id,
                        jobs.c.revision,
                        revisions.c.payload,
                    ).join(
                        revisions,
                        (jobs.c.id == revisions.c.job_id) & (jobs.c.revision == revisions.c.number),
                    )
                )
                .mappings()
                .all()
            )
            for row in rows:
                existing = (
                    connection.execute(
                        select(filter_decisions).where(
                            (filter_decisions.c.job_id == row["id"])
                            & (filter_decisions.c.revision == row["revision"])
                            & (filter_decisions.c.config_hash == config_hash)
                        )
                    )
                    .mappings()
                    .first()
                )
                if existing:
                    counts[existing["decision"]] += 1
                    continue
                post = Posting.model_validate_json(json.dumps({**row["payload"], "raw_record": {}}))
                decision = evaluate(post, profile, policy)
                counts[decision.decision] += 1
                connection.execute(
                    filter_decisions.insert().values(
                        job_id=row["id"],
                        revision=row["revision"],
                        config_hash=config_hash,
                        decision=decision.decision,
                        location_rank=decision.location_rank,
                        details=decision.model_dump(mode="json"),
                        evaluated_at=datetime.now(UTC).isoformat(),
                    )
                )
        return {"config_hash": config_hash, "counts": counts, "job_count": sum(counts.values())}

    def _emit(
        self,
        connection,
        source_run_id,
        job_id,
        alias_id,
        kind,
        seen,
        fields=None,
        revision=None,
    ):
        run_id = connection.scalar(
            select(source_runs.c.run_id).where(source_runs.c.id == source_run_id)
        )
        connection.execute(
            changes.insert().values(
                event_key=f"{source_run_id}:{job_id}:{alias_id}:{kind}:{revision}",
                run_id=run_id,
                source_run_id=source_run_id,
                job_id=job_id,
                alias_id=alias_id,
                kind=kind,
                observed_at=seen,
                fields=fields or {},
                revision=revision,
            )
        )

    def _reconcile(self, connection, snapshot, source_run_id, policy):
        seen = _timestamp(snapshot.completed_at)
        started = _timestamp(snapshot.started_at)
        if started > seen:
            raise StorageError("Collection completion precedes its start")
        scope_filter = (scopes.c.source_key == snapshot.source_key) & (
            scopes.c.scope_key == snapshot.scope_key
        )
        scope = connection.execute(select(scopes).where(scope_filter)).mappings().first()
        # Older or simultaneous polls cannot contribute another omission or erase a cooldown.
        if scope and started <= scope["checked_at"]:
            return
        scope_parts = snapshot.scope_key.split(":", 1)
        if len(scope_parts) != 2:
            raise StorageError("Invalid collection scope")
        provider, board = scope_parts
        tracked = (
            connection.execute(
                select(
                    aliases,
                    presence.c.source_key,
                    presence.c.state,
                    presence.c.misses,
                    presence.c.absent_since,
                    presence.c.checked_at,
                )
                .outerjoin(presence)
                .where((aliases.c.provider == provider) & (aliases.c.scope == board))
            )
            .mappings()
            .all()
        )
        observed = {post.source_post_id for post in snapshot.records}
        policy_hash = _digest(policy.model_dump())
        reset = scope is not None and scope["policy_hash"] != policy_hash
        previous_total = scope["total"] if scope else len(observed)
        anomalous = snapshot.status == "complete" and (
            not observed
            or (
                previous_total > 0
                and (previous_total - len(observed)) / previous_total >= policy.depletion_fraction
            )
        )
        signature = _digest(sorted(observed)) if anomalous else None
        confirmed = (
            anomalous
            and scope is not None
            and not reset
            and scope["anomaly_signature"] == signature
        )
        usable = snapshot.status == "complete" and (not anomalous or confirmed)
        for row in tracked:
            state_filter = presence.c.alias_id == row["id"]
            if row["post_id"] in observed:
                if row["checked_at"] and seen <= row["checked_at"]:
                    continue
                if row["state"] in {"missing", "removed_from_source"}:
                    self._emit(
                        connection,
                        source_run_id,
                        row["job_id"],
                        row["id"],
                        "reopened" if row["state"] == "removed_from_source" else "returned",
                        seen,
                    )
                values = dict(
                    source_key=snapshot.source_key,
                    state="listed",
                    misses=0,
                    absent_since=None,
                    checked_at=seen,
                )
                if row["state"] is None:
                    connection.execute(presence.insert().values(alias_id=row["id"], **values))
                else:
                    connection.execute(presence.update().where(state_filter).values(**values))
                continue
            if row["source_key"] != snapshot.source_key:
                continue
            if row["checked_at"] and started <= row["checked_at"]:
                continue
            if not usable or reset:
                connection.execute(
                    presence.update()
                    .where(state_filter)
                    .values(
                        misses=0,
                        absent_since=None,
                        checked_at=seen,
                    )
                )
                continue
            misses = row["misses"] + 1
            since = row["absent_since"] or seen
            absent = datetime.fromisoformat(seen) - datetime.fromisoformat(since)
            state = "missing"
            if row["state"] == "removed_from_source" or (
                misses >= policy.complete_omissions_required
                and absent >= timedelta(hours=policy.minimum_absence_hours)
            ):
                state = "removed_from_source"
            if state != row["state"]:
                self._emit(connection, source_run_id, row["job_id"], row["id"], state, seen)
            connection.execute(
                presence.update()
                .where(state_filter)
                .values(
                    state=state,
                    misses=misses,
                    absent_since=since,
                    checked_at=seen,
                )
            )
        values = dict(
            checked_at=seen,
            total=len(observed) if usable else previous_total,
            anomaly_signature=signature if snapshot.status == "complete" else None,
            policy_hash=policy_hash,
        )
        if scope:
            connection.execute(scopes.update().where(scope_filter).values(**values))
        else:
            connection.execute(
                scopes.insert().values(
                    source_key=snapshot.source_key,
                    scope_key=snapshot.scope_key,
                    **values,
                )
            )


def list_jobs(
    path: Path,
    *,
    limit: int = 100,
    offset: int = 0,
    config_hash: str | None = None,
    decisions: set[str] | None = None,
) -> list[dict]:
    if limit < 1 or offset < 0:
        raise StorageError("Job limit must be positive and offset nonnegative")
    if not path.is_file():
        raise StorageError("Database does not exist. Run collect with --persist first")
    engine = _engine(path.resolve(), readonly=True)
    try:
        with engine.connect() as connection:
            _check_schema(connection, allow_legacy=True)
            if decisions and (not config_hash or not decisions <= {"keep", "review", "exclude"}):
                raise StorageError(
                    "Decision filtering requires a current configuration and valid labels"
                )
            statement = (
                select(
                    jobs, revisions.c.payload, filter_decisions.c.details.label("filter_decision")
                )
                .select_from(jobs)
                .join(
                    revisions,
                    (jobs.c.id == revisions.c.job_id) & (jobs.c.revision == revisions.c.number),
                )
                .outerjoin(
                    filter_decisions,
                    (filter_decisions.c.job_id == jobs.c.id)
                    & (filter_decisions.c.revision == jobs.c.revision)
                    & (filter_decisions.c.config_hash == config_hash),
                )
            )
            if decisions:
                pending = connection.execute(
                    statement.where(filter_decisions.c.job_id.is_(None)).limit(1)
                ).first()
                if pending:
                    raise StorageError(
                        "Filter decisions are missing or stale. Run jobs refilter first"
                    )
                statement = statement.where(filter_decisions.c.decision.in_(decisions))
            statement = (
                statement.order_by(
                    filter_decisions.c.location_rank.is_(None),
                    filter_decisions.c.location_rank,
                    jobs.c.first_seen,
                    jobs.c.id,
                )
                .limit(limit)
                .offset(offset)
            )
            result = [dict(row) for row in connection.execute(statement).mappings()]
            for row in result:
                states = list(
                    connection.scalars(
                        select(presence.c.state)
                        .select_from(aliases.outerjoin(presence))
                        .where(aliases.c.job_id == row["id"])
                    )
                )
                row["availability"] = (
                    "listed"
                    if "listed" in states
                    else "removed_from_source"
                    if states and all(state == "removed_from_source" for state in states)
                    else "uncertain"
                )
            return result
    finally:
        engine.dispose()


def get_latest_revisions(path: Path, job_ids: set[str]) -> dict[str, dict]:
    """Select a bounded batch of current immutable revisions in one read-only query."""
    if len(job_ids) > 128:
        raise StorageError("At most 128 job identities can be selected together")
    if not job_ids:
        return {}
    if not path.is_file():
        raise StorageError("Database does not exist. Run collect with --persist first")
    engine = _engine(path.resolve(), readonly=True)
    try:
        with engine.connect() as connection:
            _check_schema(connection, allow_legacy=True)
            statement = (
                select(
                    revisions.c.job_id,
                    revisions.c.number,
                    revisions.c.fingerprint,
                    revisions.c.payload,
                )
                .join(jobs, jobs.c.id == revisions.c.job_id)
                .where(jobs.c.id.in_(sorted(job_ids)), revisions.c.number == jobs.c.revision)
            )
            return {row["job_id"]: dict(row) for row in connection.execute(statement).mappings()}
    finally:
        engine.dispose()


def get_revision(path: Path, job_id: str, *, number: int | None = None) -> dict:
    """Read a specific immutable revision, or select the current one in one query."""
    if number is not None and number < 1:
        raise StorageError("Revision number must be positive")
    if not path.is_file():
        raise StorageError("Database does not exist. Run collect with --persist first")
    engine = _engine(path.resolve(), readonly=True)
    try:
        with engine.connect() as connection:
            _check_schema(connection, allow_legacy=True)
            statement = (
                select(
                    revisions.c.job_id,
                    revisions.c.number,
                    revisions.c.fingerprint,
                    revisions.c.payload,
                )
                .join(jobs, jobs.c.id == revisions.c.job_id)
                .where(jobs.c.id == job_id)
                .where(revisions.c.number == (jobs.c.revision if number is None else number))
            )
            row = connection.execute(statement).mappings().first()
            if row is None:
                raise StorageError("Unknown job or revision")
            return dict(row)
    finally:
        engine.dispose()


def list_changes(
    path: Path, *, since_run: str | None = None, limit: int = 100, offset: int = 0
) -> list[dict]:
    if limit < 1 or offset < 0:
        raise StorageError("Change limit must be positive and offset nonnegative")
    if not path.is_file():
        raise StorageError("Database does not exist. Run collect with --persist first")
    engine = _engine(path.resolve(), readonly=True)
    try:
        with engine.connect() as connection:
            _check_schema(connection, allow_legacy=True)
            statement = select(changes)
            if since_run is not None:
                # SQLite rowid orders committed run creation, including runs without events.
                ids = (
                    connection.exec_driver_sql("SELECT id FROM collection_runs ORDER BY rowid")
                    .scalars()
                    .all()
                )
                if since_run not in ids:
                    raise StorageError("Unknown collection run ID")
                statement = statement.where(changes.c.run_id.in_(ids[ids.index(since_run) + 1 :]))
            statement = statement.order_by(changes.c.id).limit(limit).offset(offset)
            return [dict(row) for row in connection.execute(statement).mappings()]
    finally:
        engine.dispose()
