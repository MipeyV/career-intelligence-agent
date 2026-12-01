# Local search conversation and exploratory discovery

On 2026-12-01 the user requested a quieter interface, conversation-first input,
optional questions, editable/autocompleted preferences and tests of empty results.
This increment implements that bounded local journey. It adds no dependency,
inference provider, model call, source collection or deployment.

## The implemented conversation

**Ma recherche** is the initial page: one input, optional conversation settings,
and access to existing criteria/results. Detailed fields appear only after a
message or an explicit request. **Profil avancé** retains the full typed editor.
Owned monochrome outline SVGs replace emoji illustrations; native action icons
are monochrome. Fixed vector geometry is in `ui/icons.py`, never derived from
untrusted messages/source text. Light/dark palettes remain supported.

The current assistant is a **lexical preference proposal tool, not a general LLM
chatbot**. It finds configured/profile role and level terms and proposes simple
final French/English location clauses. Follow-ups replace only recognized fields;
explicit “aussi/également/also” requests add choices. The catalog supplies native
[editable multiselect autocomplete](https://docs.streamlit.io/develop/api-reference/widgets/st.multiselect).
Unrecognized formulations require manual correction; the assistant does not
understand arbitrary job semantics. Negations, conditionals and recognized
autobiographical formulations leave criteria unchanged rather than turning a
candidate fact into a desired job. These guards are conservative and incomplete
language rules, not a measured semantic classifier.

Questions are disabled by default. When enabled in **Options de conversation**,
an unrecognized role can produce one fixed optional question; answering is never
required. Messages/replies use plain text, with no HTML/Markdown interpretation.
Widget previews neutralize rich-format syntax without changing stored values.

1. Describe the search and inspect/correct the proposed roles, locations and levels.
2. Select **Prévisualiser ces critères**, review current/proposed values, then
   **Confirmer ces critères**. This affirmative button is the confirmation; the
   advanced editor retains its existing checkbox flow.
3. Select **Actualiser et voir les offres**. This explicitly refilters the saved
   profile and opens exploratory results at page one. The action is disabled while
   the visible proposal differs from the active criteria.

The conversation only edits `target_roles`, `locations` and `target_seniority`.
It preserves every other preference and all education/experience/skill/work-right
facts, dates and null/empty distinctions. Existing immutable preview, full file
context, private-file gate, locks and atomic save remain authoritative. External
changes make the conversation stale; restart it before confirming. Recalculation
is separately explicit and preserves source/cache/budget/collection state.

Limits: six turns/twelve displayed messages, 2,000 characters per input, at most
20 selections per field, 120 characters per criterion, and 512 configured catalog
entries. Unsupported existing duplicate/large/multiline lists use the advanced
editor rather than being silently normalized. Transcripts are per workspace and
browser session, with no database/log/provider persistence; restart/new conversation
discards the draft. Saved criteria alone persist in the existing private profile.
No transcript is included in SQLite backups. Local sessions are not authentication.

No CV/profile/message is sent to Ollama or a remote model. A genuinely semantic
conversation remains later work with its own contract, consent, budget, grounded
proposal validation and quality checks. Installing the approved Ollama extra is
not permission to run private inference. This increment does not parse a CV or
infer qualifications, employment availability, salary or legal work rights.

## Softer presentation with explicit uncertainty

The UI now defaults to **À explorer**: current `keep` and `review` decisions.
Previously, starting at `keep` could display zero while hundreds of uncertain
opportunities were still stored. Explicit policy gaps remain accessible separately;
unknown requirements and missing junior/pay/location information never become
hard rejection simply because the initial view changed.

Discovery ordering is deterministic: current `keep` first, then native role-match
evidence, shared title words, confirmed location, and the original stable
observation/job-ID ordering for ties. Shared words are a lexical hint, never a
semantic role equivalence, approved matching review, score or hiring probability.
Related/ambiguous titles keep their original `review` state. Missing hint evaluation
is null; false means no shared word was found within supported inputs.

The query API preserves `order="recorded"` and its previous decision defaults.
The UI explicitly selects `order="discovery"`; the filter evaluator/version,
profile hashes, source normalization and historical decisions are unchanged.
Title hints accept at most 128 distinct preference tokens/16,384 role characters;
source titles over 10,000 characters yield no hint instead of truncation. These
are additional input limits within the existing bounded read-only SQL snapshot.

**Comprendre les résultats** exposes decision counts, company coverage and counts
of role/location uncertainty and configured seniority gaps for the browsing scope
before decision selection. Reasons can overlap and include excluded jobs; they
are not a partition or an accuracy metric. No source/model/error payload is echoed.

## Public-source diagnosis, separate from synthetic tests

Six explicit scenarios were replayed on 2026-12-01 over the 630 normalized public
Anthropic pilot postings, using synthetic preferences and the configured policy.
The read-only reconstruction is the same normalized input used by native refilter;
raw markup is not evaluated. No private candidate was evaluated or new API accessed.

| Synthetic scenario | Keep | Review | Explicit gap | Explorable |
| --- | ---: | ---: | ---: | ---: |
| Configured example profile | 0 | 496 | 134 | 496 |
| ML Engineer, no location preference | 0 | 496 | 134 | 496 |
| Machine Learning Engineer, no location preference | 0 | 496 | 134 | 496 |
| Research Engineer, Paris | 0 | 496 | 134 | 496 |
| Research Engineer, San Francisco | 25 | 471 | 134 | 496 |
| Research Engineer, San Francisco, Junior preference | 25 | 471 | 134 | 496 |

The ML aliases produce the same result, but neither configured title spelling is
present as a role match in this lot. Another job title may be relevant; shared words
can aid exploration without proving equivalence. Adding a junior preference in the
last scenario creates no rejection merely for missing junior labels. The pilot
covers **one employer**, not the job market. These are mechanical observations,
not human-labelled relevance, eligibility, parser/model quality or personal fit.

## Verification

Offline Windows/Python 3.12.14 checks passed 1,462 base tests, 1,548 with Ollama and
1,481 with dashboard. Thirty-five new cases cover lexical bounds/ambiguity,
strict-zero versus retained uncertainty, title hints, read-only diagnostics/order,
actual conversation/autocomplete/confirmation, stale workspaces and safe rendering.
Ruff lint/format, offline source/wheel build and isolated wheel checks passed for
all three variants, including installed conversation rendering. The unchanged
16-case synthetic evaluator retained zero model calls, zero replayed events and
equal backup/restore state; its annotations still await independent human review.

Browser QA on a disposable public-database copy completed message → preview →
confirmation → explicit refilter, showing 496 exploratory results for the synthetic
Research Engineer/Paris request. Default questions were absent. Light/dark and a
390-pixel viewport were inspected without document overflow, browser exception or
external resource observed. Original example/public-database hashes were preserved.
Windows/Linux CI retains its base/Ollama/dashboard matrix. Broader semantic quality,
personal source coverage, CV import and authenticated shared access remain pending.
