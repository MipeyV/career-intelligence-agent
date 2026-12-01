"""Private profile file snapshots, compare-and-swap writes and explicit deterministic refilter."""

import hashlib
import json
import os
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import LargeBinary, cast, func, select
from sqlalchemy.exc import SQLAlchemyError

from career_intelligence.config import (
    CandidateProfile,
    CompanyWatchlist,
    LoadedConfiguration,
    Settings,
)
from career_intelligence.persistence.sqlite import (
    StorageError,
    Store,
    _check_schema,
    _engine,
    _writer_lock,
    jobs,
    revisions,
)
from career_intelligence.shared.hashing import canonical_hash
from career_intelligence.shared.validation import ConfigurationError
from career_intelligence.shared.yaml import MAX_CONFIG_BYTES, model_from_bytes


class ProfileEditError(RuntimeError):
    def __init__(self, code, sections=()):
        self.code = code
        self.sections = tuple(sections)
        super().__init__(code)


@dataclass(frozen=True)
class ProfileSnapshot:
    config_path: Path = field(repr=False)
    profile_path: Path = field(repr=False)
    workspace_id: str
    context_sha: str
    profile_sha: str
    profile_json: bytes = field(repr=False)
    loaded: LoadedConfiguration = field(repr=False)


def _read(path):
    with path.open("rb") as stream:
        payload = stream.read(MAX_CONFIG_BYTES + 1)
    if len(payload) > MAX_CONFIG_BYTES:
        raise ProfileEditError("file_limit")
    return payload


def read_snapshot(config_path: Path) -> ProfileSnapshot:
    try:
        config_path = Path(config_path).resolve()
        settings_bytes = _read(config_path)
        settings = model_from_bytes(settings_bytes, Settings)
        paths = {
            name: (config_path.parent / getattr(settings, name)).resolve()
            for name in ("profile_file", "companies_file", "database_path")
        }
        # Reject the final profile symlink before discarding its declared path spelling.
        declared = config_path.parent / settings.profile_file
        if declared.is_symlink():
            raise ProfileEditError("protected_profile")
        profile_bytes = _read(paths["profile_file"])
        watchlist_bytes = _read(paths["companies_file"])
        profile = model_from_bytes(profile_bytes, CandidateProfile)
        watchlist = model_from_bytes(watchlist_bytes, CompanyWatchlist)
        settings = settings.model_copy(update=paths)
        identity = {"config": str(config_path), **{name: str(path) for name, path in paths.items()}}
        return ProfileSnapshot(
            config_path,
            paths["profile_file"],
            canonical_hash(identity),
            canonical_hash(
                {
                    "identity": identity,
                    "settings": hashlib.sha256(settings_bytes).hexdigest(),
                    "watchlist": hashlib.sha256(watchlist_bytes).hexdigest(),
                }
            ),
            hashlib.sha256(profile_bytes).hexdigest(),
            profile.model_dump_json().encode("utf-8"),
            LoadedConfiguration(settings, profile, watchlist),
        )
    except (OSError, ConfigurationError, ValueError, RecursionError):
        raise ProfileEditError("invalid_workspace") from None


def editable(snapshot, enabled):
    if enabled is not True:
        raise ProfileEditError("editing_disabled")
    if (
        snapshot.profile_path.parent != snapshot.config_path.parent
        or snapshot.profile_path.name not in {"profile.local.yml", "profile.local.yaml"}
        or snapshot.profile_path.is_symlink()
    ):
        raise ProfileEditError("protected_profile")


def assert_current(snapshot):
    current = read_snapshot(snapshot.config_path)
    if (current.workspace_id, current.context_sha, current.profile_sha) != (
        snapshot.workspace_id,
        snapshot.context_sha,
        snapshot.profile_sha,
    ):
        raise ProfileEditError("conflict")
    return current


@contextmanager
def profile_lock(snapshot):
    path = snapshot.profile_path.with_name(snapshot.profile_path.name + ".profile.lock")
    try:
        if path.is_symlink():
            raise ProfileEditError("locked")
        lock = _writer_lock(path)
        lock.__enter__()
    except (OSError, StorageError):
        raise ProfileEditError("locked") from None
    try:
        yield
    finally:
        lock.__exit__(None, None, None)


def replace_profile(snapshot, payload: bytes, *, enabled: bool):
    editable(snapshot, enabled)
    model_from_bytes(payload, CandidateProfile)
    temporary = None
    try:
        with profile_lock(snapshot):
            assert_current(snapshot)
            descriptor, name = tempfile.mkstemp(
                prefix=".profile-", suffix=".tmp", dir=snapshot.profile_path.parent
            )
            temporary = Path(name)
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            # Recheck after preparing the replacement, before the single atomic file operation.
            assert_current(snapshot)
            os.replace(temporary, snapshot.profile_path)
            temporary = None
    except OSError:
        raise ProfileEditError("write_failed") from None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def initialize_workspace(config_path: Path, destination: Path) -> Path:
    """Publish a new private config/profile directory; never replace the source or a target."""
    snapshot = read_snapshot(config_path)
    destination = Path(destination).absolute()
    if destination.suffix != ".local" or destination.exists() or destination.is_symlink():
        raise ProfileEditError("invalid_destination")
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination = destination.parent.resolve() / destination.name
    temporary = Path(tempfile.mkdtemp(prefix=".workspace-", dir=destination.parent))
    created = []
    try:
        settings = snapshot.loaded.settings.model_dump(mode="json")
        settings["profile_file"] = "profile.local.yml"
        for name, payload in (
            ("profile.local.yml", snapshot.profile_json),
            ("settings.local.yml", json.dumps(settings).encode("utf-8")),
        ):
            path = temporary / name
            with path.open("xb") as stream:
                created.append(path)
                os.chmod(path, 0o600)
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
        assert_current(snapshot)
        if destination.exists() or temporary.parent != destination.parent:
            raise ProfileEditError("invalid_destination")
        temporary.rename(destination)
        created.clear()
        return destination / "settings.local.yml"
    except OSError:
        raise ProfileEditError("write_failed") from None
    finally:
        for path in created:
            path.unlink(missing_ok=True)
        if temporary.exists():
            temporary.rmdir()


def refilter_snapshot(snapshot, *, enabled):
    """Use existing deterministic aggregation, with no migrations or collection recovery."""
    editable(snapshot, enabled)
    with profile_lock(snapshot):
        current = assert_current(snapshot)
        path = current.loaded.settings.database_path
        if not path.is_file():
            raise ProfileEditError("database_unavailable")
        engine = None
        try:
            with _writer_lock(path.with_name(path.name + ".lock")):
                engine = _engine(path)
                with engine.connect() as connection:
                    _check_schema(connection)
                    count, size = connection.execute(
                        select(
                            func.count(),
                            func.coalesce(
                                func.sum(func.length(cast(revisions.c.payload, LargeBinary))), 0
                            ),
                        ).select_from(
                            jobs.join(
                                revisions,
                                (jobs.c.id == revisions.c.job_id)
                                & (jobs.c.revision == revisions.c.number),
                            )
                        )
                    ).one()
                    if count > 10000 or size > 16 * 1024 * 1024:
                        raise ProfileEditError("refilter_limit")
                # Deliberately do not enter Store: that would migrate/recover collection state.
                store = Store(path, recover_collection=False)
                store.engine = engine
                return store.refilter(current.loaded.profile, current.loaded.settings.filters)
        except (StorageError, SQLAlchemyError, OSError, ValueError):
            raise ProfileEditError("refilter_failed") from None
        finally:
            if engine is not None:
                engine.dispose()
