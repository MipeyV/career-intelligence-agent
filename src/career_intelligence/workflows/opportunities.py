"""Workspace-scoped read-only composition, independent of the UI framework."""

import re
from urllib.parse import urlsplit

from career_intelligence.analysis.filtering import configuration_hash
from career_intelligence.config import LoadedConfiguration
from career_intelligence.persistence.opportunities import read_opportunities
from career_intelligence.persistence.sqlite import StorageError
from career_intelligence.shared.description import format_description
from career_intelligence.shared.opportunities import (
    OpportunityPage,
    OpportunityQuery,
    OpportunityReadError,
)
from career_intelligence.shared.search import words


def application_link(value: str | None) -> str | None:
    """Explicit navigation only; no credential-bearing, executable or malformed URL."""
    if not value or len(value) > 4096 or re.search(r"[\s\\\x00-\x1f\x7f]", value):
        return None
    try:
        parts = urlsplit(value)
        if (
            parts.scheme != "https"
            or not parts.hostname
            or parts.username is not None
            or parts.password is not None
            or (parts.port is not None and not 1 <= parts.port <= 65535)
        ):
            return None
    except ValueError:
        return None
    return value


def opportunities(loaded: LoadedConfiguration, query: OpportunityQuery) -> OpportunityPage:
    """The caller supplies operator-loaded configuration, never a browser-selected path."""
    try:
        title_terms = None
        if query.order == "discovery":
            roles = loaded.profile.preferences.target_roles
            if sum(map(len, roles)) > 16384:
                raise OpportunityReadError("Discovery terms exceed supported bounds")
            title_terms = frozenset(word for role in roles for word in words(role))
            if len(title_terms) > 128:
                raise OpportunityReadError("Discovery terms exceed supported bounds")
        page = read_opportunities(
            loaded.settings.database_path,
            query,
            configuration_hash(loaded.profile, loaded.settings.filters),
            title_terms=title_terms,
        )
    except (StorageError, OSError):
        raise OpportunityReadError("Opportunities are unavailable or invalid") from None

    def safe(item):
        return item.model_copy(
            update={
                "application_url": application_link(item.application_url),
                "description_view": format_description(item.description, item.source_html),
                "source_html": None,
            }
        )

    return page.model_copy(
        update={
            "items": tuple(safe(item) for item in page.items),
            "selected": safe(page.selected) if page.selected else None,
        }
    )
