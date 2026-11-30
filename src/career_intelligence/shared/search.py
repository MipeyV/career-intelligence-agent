"""Deterministic lexical search, separate from matching policies and semantic models."""

import re
import unicodedata


def words(text: str) -> set[str]:
    folded = unicodedata.normalize("NFKD", text.casefold())
    plain = "".join(char for char in folded if not unicodedata.combining(char))
    return set(re.findall(r"\w+(?:[+#%]+)?", plain))


def word_matcher(query: str):
    terms = words(query) if any(char.isalnum() for char in query) else set()

    # Punctuation-only queries remain literal rather than matching every record.
    def matches(value):
        return int(terms <= words(value) if terms else query.strip().casefold() in value.casefold())

    return matches
