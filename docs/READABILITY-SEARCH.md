# Faithful descriptions and flexible lexical search (P1b)

Requested after the P1 dashboard: improve reading and reduce phrase sensitivity
before returning to P2's profile/search editing. This increment adds no dependency,
inference, external service, database migration or source collection.

## Descriptions

The dashboard restores source headings, flat bullet/decimal lists and explicit
`strong`/`b` emphasis when supported. It selects only the current revision's
Greenhouse `raw_record.content`, capped at 300,000 UTF-8 bytes. Raw metadata and
markup are not returned in application results or sent to the browser.

Before formatting, the existing source normalizer must reproduce the exact stored
description preview. The derived blocks must then reproduce that same text, in
order, character for character when joined. Unsupported/malformed/ambiguous,
nested-list, excessive or mismatched markup falls back to the entire stored plain
text. Truncated descriptions normally cannot bind to complete markup and retain
the existing visible 100,000-code-point preview limit. Null and empty remain distinct.

No paragraph is guessed to be a requirement/list, no sentence is summarized or
translated and no word is labeled important by a model. Bold means employer
emphasis, not candidate relevance. Multiple paragraphs within one list item stay
within that item. Decimal starts/item values are preserved; unsupported list
numbering falls back rather than inventing a sequence. The original stored text
remains available in its own expander.

Parsing accepts at most 128 blocks, 10,000 parser events and bounded emphasis/hidden
stacks. Tables, nested lists, code and other unsupported structures retain plain
text. The renderer emits only fixed headings/list/emphasis delimiters and escapes
every ASCII punctuation character in source fragments. HTML rendering remains
disabled. Source links/images/scripts/attributes, Markdown, math and emoji syntax
cannot introduce active formatting/resources; only the separate validated official
application link is offered for explicit navigation.

The source normalizer moved unchanged to `shared/html.py`; Greenhouse retains its
`_description_text` import alias. Normalization, source payloads/fingerprints,
extraction prompts/native/cache schemas, review bindings and budgets do not change.
Presentation is a derived view, not an extracted or approved analysis.

## Search modes

The dashboard defaults to **Tous les mots**: every Unicode word must occur in the
combined title/company/location fields, in any order, with case and accents
normalized. C++, C# and percentage suffixes remain distinct tokens. There is no
automatic stemming, typo correction, translation, synonym expansion, semantic
embedding or model call. Description/skills text is not searched in this increment.

| Query | Stored text | Word-mode result |
| --- | --- | --- |
| engineer research | Research Engineer | Match |
| ingenieur etudes | Ingénieur ÉTUDES | Match |
| C++ | C Engineer | No match |
| ML | Machine Learning | No synonym expansion |
| enginer | Engineer | No typo correction |

**Phrase littérale** retains the old contiguous NFKC/casefold substring behavior,
including punctuation and accents. The application query contract still defaults
to this legacy mode; only the dashboard chooses word mode initially. Punctuation-
only queries remain literal, and whitespace-only word queries are empty searches.
The exact-company filter is unchanged. Query text remains capped at 120 characters;
existing page/SQLite VM budgets, snapshot consistency and full-scope counts apply.
Switching mode resets pagination. Search never changes filtering, eligibility,
rank, source presence or application state, and uses the existing display order.

An intelligent semantic search remains separate work: define actual retrieval
needs and a reviewed test set, measure lexical/alias baselines, then consider
additional mechanisms/providers if warranted. Configured discovery aliases already
belong to filtering; they are not silently treated as a general search engine.

## Verification

Tests cover source projection, block/byte/event limits, hidden/active content,
escaped markup, ordered values, multi-paragraph items, malformed/nested fallback,
null/empty, literal/word modes, accents/technical tokens, counts/pagination, raw
content non-exposure and byte-identical database preservation. Actual offline
Streamlit AppTest checks rendered bold/lists with HTML disabled and the original
text, plus word/phrase switching. Existing normalization/hash and legacy-read tests
remain authoritative. Default CI remains offline in base/Ollama/dashboard variants.

A read-only sample of the first 20 stored public pilot jobs supported source
formatting for all 20, with exact text projection. It is not a completeness or
semantic-quality benchmark and does not establish support for every source layout.
No new source/model trial, private-profile sharing or human annotation is implied.

Final local verification passed 1,402 base tests (five optional modules skipped),
1,488 Ollama tests (one UI module skipped) and 1,405 dashboard tests (four Ollama
modules skipped), including 38 added cases. Ruff lint/format, source/wheel builds
and isolated base/Ollama/dashboard wheel checks passed. Eight UTF-8 documents
passed 113 local link/anchor checks. A direct comparison verified that the moved
normalizer source is unchanged apart from its function name/import location;
dependency files and original database hashes are unchanged. The 16-case synthetic
evaluator made zero model calls/replayed events and matched backup/restore;
restored dashboard queries match in both search modes. Browser inspection confirmed
real headings, lists and bold with no external resource requests. The reversed
`engineer research` query returned 40 word-mode matches in the stored public pilot.
