"""Validated preview/confirmation over private local profile files; no inference."""

import hashlib
import json
from dataclasses import dataclass, field

from pydantic import ValidationError

from career_intelligence.analysis.search_intent import (
    SearchIntentError,
    propose_search,
    search_catalog,
)
from career_intelligence.config import CandidateProfile
from career_intelligence.persistence.profile import (
    ProfileEditError,
    ProfileSnapshot,
    editable,
    initialize_workspace,
    read_snapshot,
    refilter_snapshot,
    replace_profile,
)
from career_intelligence.shared.validation import ConfigurationError
from career_intelligence.shared.yaml import MAX_CONFIG_BYTES, model_from_bytes


@dataclass(frozen=True)
class ProfilePreview:
    snapshot: ProfileSnapshot = field(repr=False)
    candidate_json: bytes = field(repr=False)
    candidate_sha: str
    changed_sections: tuple[str, ...]


def preview_profile(snapshot, candidate, *, enabled):
    editable(snapshot, enabled)
    try:
        payload = json.dumps(candidate, ensure_ascii=False, allow_nan=False).encode("utf-8")
        if len(payload) > MAX_CONFIG_BYTES:
            raise ProfileEditError("file_limit")
        validated = CandidateProfile.model_validate(json.loads(payload))
        payload = validated.model_dump_json().encode("utf-8")
        if len(payload) > MAX_CONFIG_BYTES:
            raise ProfileEditError("file_limit")
    except ValidationError as exc:
        sections = sorted(
            {
                error["loc"][0]
                for error in exc.errors(include_input=False)
                if error["loc"] and error["loc"][0] in CandidateProfile.model_fields
            }
        )
        raise ProfileEditError("invalid_profile", sections) from None
    except (ValueError, TypeError, UnicodeError, ConfigurationError, RecursionError):
        raise ProfileEditError("invalid_profile") from None
    before, after = json.loads(snapshot.profile_json), json.loads(payload)
    return ProfilePreview(
        snapshot,
        payload,
        hashlib.sha256(payload).hexdigest(),
        tuple(key for key in before if before[key] != after[key]),
    )


def save_profile(preview: ProfilePreview, *, confirmed: bool, enabled: bool):
    if confirmed is not True:
        raise ProfileEditError("confirmation_required")
    if hashlib.sha256(preview.candidate_json).hexdigest() != preview.candidate_sha:
        raise ProfileEditError("invalid_preview")
    # Revalidate the exact reviewed immutable bytes before any write.
    try:
        candidate = model_from_bytes(preview.candidate_json, CandidateProfile)
    except ConfigurationError:
        raise ProfileEditError("invalid_preview") from None
    baseline = json.loads(preview.snapshot.profile_json)
    if candidate.model_dump(mode="json") == baseline:
        raise ProfileEditError("no_changes")
    replace_profile(preview.snapshot, preview.candidate_json, enabled=enabled)
    try:
        return read_snapshot(preview.snapshot.config_path)
    except ProfileEditError:
        raise ProfileEditError("save_state_unknown") from None


__all__ = [
    "ProfileEditError",
    "ProfileSnapshot",
    "editable",
    "initialize_workspace",
    "read_snapshot",
    "refilter_snapshot",
    "preview_profile",
    "save_profile",
    "SearchIntentError",
    "search_catalog",
    "propose_search",
]
