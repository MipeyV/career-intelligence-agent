"""Lexical preference proposals are bounded, conservative and never candidate facts."""

from dataclasses import replace

import pytest

from career_intelligence.analysis.search_intent import (
    SearchCatalog,
    SearchIntentError,
    propose_search,
    search_catalog,
)
from career_intelligence.config import load_configuration

CATALOG = SearchCatalog(
    ("ML Engineer", "Machine Learning Engineer", "Data Scientist"),
    ("France", "London"),
    ("Junior", "Graduate"),
)


@pytest.mark.parametrize(
    "message,roles,locations,levels",
    [
        (
            "Je cherche un poste de ML Engineer junior à Paris",
            ("ML Engineer",),
            ("Paris",),
            ("Junior",),
        ),
        ("I want a Data Scientist in London", ("Data Scientist",), ("London",), None),
        (
            "Machine Learning Engineer à Paris ou London",
            ("Machine Learning Engineer",),
            ("Paris", "London"),
            None,
        ),
        ("Bonjour", None, None, None),
        ("ML Engineers", None, None, None),
        ("Data Scientist à partir de janvier 2027", ("Data Scientist",), None, None),
    ],
)
def test_positive_requests_are_proposals_only(message, roles, locations, levels):
    result = propose_search(message, CATALOG)
    assert (result.roles, result.locations, result.levels) == (roles, locations, levels)
    assert not result.blocked
    assert "Paris" not in repr(result)


@pytest.mark.parametrize(
    "message",
    [
        "Pas de ML Engineer à Paris",
        "Data Scientist sans London",
        "Not a Data Scientist",
        "ML Engineer si je peux travailler en France",
        "Avoid Graduate",
        "Aucun poste à Paris",
        "Je suis Data Scientist",
        "Je suis diplômé en 2027 avec Python",
        "I am a ML Engineer",
    ],
)
def test_negative_or_conditional_messages_leave_criteria_untouched(message):
    result = propose_search(message, CATALOG)
    assert result.blocked and result.roles is result.locations is result.levels is None


@pytest.mark.parametrize("message", ["", " ", "x" * 2001, None])
def test_invalid_messages_have_safe_diagnostics(message):
    with pytest.raises(SearchIntentError, match="message_limit"):
        propose_search(message, CATALOG)


def test_additive_proposals_and_longest_literal_match():
    result = propose_search("Aussi Machine Learning Engineer", CATALOG)
    assert result.additive and result.roles == ("Machine Learning Engineer",)
    catalog = SearchCatalog(("Engineer", "ML Engineer"), (), ())
    assert propose_search("ML Engineer", catalog).roles == ("ML Engineer",)


def test_catalog_is_configured_bounded_and_contains_no_invented_preferences(config_files):
    loaded = load_configuration(config_files[0])
    catalog = search_catalog(loaded.profile, loaded.settings.filters)
    assert catalog.roles == ("Machine Learning Engineer",) and catalog.locations == ()
    with pytest.raises(SearchIntentError, match="catalog_limit"):
        propose_search("Hello", replace(catalog, roles=("x",) * 513))
    with pytest.raises(SearchIntentError, match="catalog_limit"):
        propose_search("Hello", replace(catalog, roles=("PRIVATE" * 50,)))
