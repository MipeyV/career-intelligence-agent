"""Bounded local lexical proposals for search preferences; never verified candidate facts."""

import re
import unicodedata
from dataclasses import dataclass, field

from career_intelligence.config import CandidateProfile, FilterPolicy


class SearchIntentError(ValueError):
    """Fixed safe failure, with no private input in diagnostics."""


@dataclass(frozen=True)
class SearchCatalog:
    roles: tuple[str, ...] = field(repr=False)
    locations: tuple[str, ...] = field(repr=False)
    levels: tuple[str, ...] = field(repr=False)


@dataclass(frozen=True)
class SearchProposal:
    roles: tuple[str, ...] | None = field(default=None, repr=False)
    locations: tuple[str, ...] | None = field(default=None, repr=False)
    levels: tuple[str, ...] | None = field(default=None, repr=False)
    blocked: bool = False
    additive: bool = False


def _tokens(text):
    normalized = unicodedata.normalize("NFKD", text.casefold())
    plain = "".join(char for char in normalized if not unicodedata.combining(char))
    return tuple(re.findall(r"\w+(?:[+#]+)?", plain))


def search_catalog(profile: CandidateProfile, policy: FilterPolicy) -> SearchCatalog:
    groups = (
        [
            *profile.preferences.target_roles,
            *(term for terms in policy.role_aliases.values() for term in terms),
        ],
        [
            *profile.preferences.locations,
            *(term for terms in policy.location_aliases.values() for term in terms),
        ],
        [*profile.preferences.target_seniority, *policy.excluded_title_seniority],
    )
    if sum(map(len, groups)) > 512 or any(
        len(term) > 120 or "\n" in term or "\r" in term for group in groups for term in group
    ):
        raise SearchIntentError("catalog_limit")
    return SearchCatalog(*(tuple(dict.fromkeys(group)) for group in groups))


def _find(text, choices):
    tokens = _tokens(text)
    matches, covered = [], set()
    for choice in sorted(choices, key=lambda value: -len(_tokens(value))):
        phrase = _tokens(choice)
        if not phrase:
            continue
        for start in range(len(tokens) - len(phrase) + 1):
            indices = set(range(start, start + len(phrase)))
            if tokens[start : start + len(phrase)] == phrase and not indices & covered:
                matches.append((start, choice))
                covered.update(indices)
                break
    return tuple(value for _, value in sorted(matches)) or None


def propose_search(message: str, catalog: SearchCatalog) -> SearchProposal:
    if not isinstance(message, str) or not message.strip() or len(message) > 2000:
        raise SearchIntentError("message_limit")
    if not isinstance(catalog, SearchCatalog):
        raise SearchIntentError("catalog_limit")
    groups = (catalog.roles, catalog.locations, catalog.levels)
    if any(not isinstance(group, tuple) for group in groups) or sum(map(len, groups)) > 512:
        raise SearchIntentError("catalog_limit")
    if any(
        not isinstance(term, str) or len(term) > 120 or "\n" in term or "\r" in term
        for group in groups
        for term in group
    ):
        raise SearchIntentError("catalog_limit")
    tokens = set(_tokens(message))
    if re.search(r"\b(?:je suis|j['’]ai|i am|i have)\b", message, re.IGNORECASE):
        return SearchProposal(blocked=True)
    # Whole-message refusal for negation/conditional requests: no inverted preferences.
    if tokens & {
        "pas",
        "sans",
        "sauf",
        "eviter",
        "not",
        "without",
        "except",
        "unless",
        "si",
        "if",
        "no",
        "never",
        "jamais",
        "avoid",
        "hors",
        "ni",
        "aucun",
    }:
        return SearchProposal(blocked=True)
    roles = _find(message, catalog.roles)
    locations = _find(message, catalog.locations)
    # A final explicit location clause is only a proposed preference, not verified geography.
    markers = list(re.finditer(r"\b(?:à|au|in)\s+", message, re.IGNORECASE))
    if markers:
        tail = message[markers[-1].end() :].rstrip(".! ")
        if not any(char in tail for char in ".;\r\n"):
            pieces = re.split(r"\s+(?:ou|or|et|and)\s+|,", tail, flags=re.IGNORECASE)
            if 1 <= len(pieces) <= 5 and all(
                1 <= len(part.strip()) <= 64
                and len(_tokens(part)) <= 5
                and not any(char.isdigit() for char in part)
                and not set(_tokens(part))
                & {"pour", "avec", "partir", "des", "depuis", "salaire", "salary", "after"}
                for part in pieces
            ):
                locations = tuple(part.strip() for part in pieces)
    return SearchProposal(
        roles=roles,
        locations=locations,
        levels=_find(message, catalog.levels),
        additive=bool(tokens & {"aussi", "egalement", "also"}),
    )
