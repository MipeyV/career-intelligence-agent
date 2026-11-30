# Experimental quote-ID extraction contract

`jobs quote-extraction` is a separate **fixture-only** experiment. A response
selects IDs from an exact source catalog instead of generating quotation text or
counting offsets. Deterministic code resolves those IDs into unreviewed native
`JobExtraction` quotations. This tests a possible input/output contract; no model
has been tested with it and no extraction-quality improvement is established.

A separate [budgeted local integration](LOCAL-QUOTE-EXTRACTION.md) now exposes
`jobs quote-extraction-local --ollama`. Its mandatory persistent reservation and
mocked-SDK checks do not change this fixture command or establish live model quality.

The existing `jobs extract`, prompt `job-extraction-v3`, native schemas, caches,
budgets, matching and reference/replay commands retain their behavior. The new
command accepts neither `--ollama` nor cache flags. Local/cloud inference, model
downloads, tracing, scheduling and profile sharing are not enabled.

## Export a catalog, then replay an ID response

Select a stored revision and export its catalog/schema/unknown-response template:

```text
uv run --locked --offline career-intelligence jobs quote-extraction --config conf/demo.local.yml --job-id JOB_ID --catalog > data/quote-catalog.json
```

Use `--revision NUMBER` for a historical revision. Otherwise the current revision
is selected. The packet's `response_template` is a separate JSON document: copy
that member to an ignored UTF-8 response file without BOM, keeping its schema version, exact
catalog hash and all extraction fields. It starts with every category null.

A synthetic collection selection has this structure:

```json
{
  "items": [{"quote_id": "q001"}],
  "empty_quote_id": null
}
```

Place it in the chosen collection field, such as `responsibilities`, only after
inspecting what `q001` refers to in **that catalog**. A scalar field uses
`{"quote_id": "q001"}`. IDs are local to the catalog, not universal facts or
category labels. Do not copy this example as an annotation for an arbitrary job.

```text
uv run --locked --offline career-intelligence jobs quote-extraction --config conf/demo.local.yml --job-id JOB_ID --response-fixture data/quote-response.json
```

The response file contains only wire-schema fields: integer `schema_version: 1`,
the exact `catalog_sha256`, and all 15 native extraction categories as nullable
selections. Missing fields are invalid. Quotation text, offsets, confidence,
reviewer/date, scores, policy overrides and extra keys are forbidden in the reply.
It is a different contract from native extraction/result/reference/cache/budget
JSON; envelopes and malformed native replies are not converted or repaired.

## Source catalog and binding

Catalog schema 1/version `source-quotes-v1` binds job ID, selected revision,
fingerprint, full original title/location/description, sequential IDs and every
quotation/evidence span. Canonical SHA-256 covers that complete snapshot. Changing
job/revision/source or catalog selection invalidates the response binding, even
when some ID names are reused. Hashes are content bindings, not authentication.

The catalog uses the existing bounded source-passage selector: at most
`max_span_hints` entries (default 64, maximum 256), each at most 512 Unicode code
points. IDs are `q001` through at most `q256`. Every entry must be an exact source
substring with distinct position and sequential ID; all entries are validated,
including those not selected by a response. Repeated text at different positions
keeps different entries. The original source fields, including null/empty values,
are preserved. Raw records, structured application URLs and profile fields are
excluded; URLs/instructions inside source text remain untrusted data.

Catalogs are bounded samples, not exhaustive facts. A suitable phrase may be
missing or divided across passages. The response must abstain with null when it
cannot select a supporting entry. An empty catalog's request schema allows only
null extraction fields. All-null results retain unknowns, not verified absences.

Prompt `job-quote-ids-v1` and the wire request schema are separate from the existing
native prompt/schema. The request supplies original source fields, catalog hash
and entries, without plaintext database IDs. Its schema restricts selectors to the
available IDs and the exact hash; the runtime validator independently checks both.

## Strict resolution and review boundary

Collections have at most 64 items with distinct IDs **within that collection**.
Reusing a source quote across different categories is permitted but does not
establish that either interpretation is correct. A nonempty collection requires
`empty_quote_id: null`; an explicitly empty collection requires `items: []` and a
known ID whose source wording actually establishes an empty set. Missing mentions
remain null. Code checks presence and structure, not the semantic empty-set claim.

Any unknown ID, wrong catalog, malformed/duplicate/nonfinite JSON, wrong type,
duplicate item ID, missing field or forbidden metadata rejects the **whole**
response. Diagnostics contain fixed reason codes and known category names only,
never unknown IDs/keys, supplied text, paths or exception messages. IDs are not
trimmed, case-folded, substituted or fuzzy-matched. Wrong native offsets/text are
not repaired; they are outside this wire contract and are refused as extra fields.

Successful resolution copies only the catalog's exact text/evidence, with
`confidence: null`. Dates/pay/negation remain complete source wording, not inferred
normalized values. Output has a separate schema-1 envelope with scope
`experimental_quote_id_fixture`, `review_required: true`, null reviewer/date,
`model_calls: 0` and `historical_generation_verified: false`. Success establishes
referential/textual presence only. It does not approve facts or feed eligibility,
matching, compensation, ranking, application state or verified profile skills.

The captured wire bytes, current full request, wire/resolved schemas, limits,
prompt/catalog versions and Python/Pydantic runtime are attributable by hashes or
explicit values. These describe the current fixture experiment, not the model or
prompt that originally produced a file. No model quality, usage or price is inferred.

## Limits, exits and persistence

The existing validated extraction limits apply. Canonical ASCII-escaped source
plus catalog content counts toward `max_input_bytes`; oversized input is refused
before response access and without exporting a truncated catalog. Prompt/schema
are outside that existing content-byte cap but inside the full request hash.
`max_output_bytes` bounds the UTF-8 **wire response**, read at most once with one
extra byte for overflow detection. Oversized/unavailable data has no claimed full
response hash. Resolved/export JSON can be larger: copied text remains bounded by
the catalog's quote-size/count and native field/item bounds; nothing is truncated.
`max_output_tokens` is a request descriptor here, not measured generation usage.

Revision, nested source data and limits are snapshotted across awaits. The shared
single-use fixture adapter retains the exact read bytes; replacing the file later
cannot replace their digest. Timeout is cooperative, and external cancellation
propagates unchanged; this is not a process-level file-read deadline.

Statuses are `catalog`, `complete`, `input_limit`, `output_limit`, `invalid_output`,
`fixture_unavailable` and `timeout`. Exit 0 means catalog export or complete wire
validation/resolution, exit 1 means a replay/limit/storage failure and exit 2 means
invalid invocation/configuration. Failed replay also emits a fixed stderr event.
Only explicitly selected local files/revisions are read; nothing is automatically
saved, cached, reserved, migrated or recovered. Normal linked configuration,
including profile validation, loads as before; no profile field is exported.

## Measured fixture demonstration and remaining work

Ignored artifacts under `data/pilot/quote-id-demo-20261130T182031Z/` contain:

- A catalog and assistant-authored ID selection for the existing synthetic
  Research Engineer revision, resolved to its exact responsibility quotation.
- Entire-response rejections for an unknown ID and a wrong catalog hash.
- A native replay of the resolved member, with complete validation and a still
  pending reference/no comparison. No review metadata was filled automatically.
- Catalog-only exports for the three existing public pilot revisions, with 12
  source quotes each, zero fixture reads/inference and human annotation pending.

All three real databases, three real reference files and the existing synthetic
database retained their hashes; backup/restore matched. Zero model calls, live
collection requests or new fixture collections occurred. Previous unsuccessful
model trials and their charges remain intact; no missing historical response was
reconstructed. These fixtures were authored by the coding assistant and are not
independent human annotations or a benchmark of any model's capabilities.

Live compatibility, semantic accuracy, completeness, context/latency and model
choice remain unvalidated. The separate local integration now provides mandatory
budget gates and complete contract/settings bindings; its mocked checks do not
replace an explicitly selected live trial. Caching still requires its own increment.
This fixture flag grants no additional inference/sharing authorization. Broader
Phase 3/6 gates remain pending.

Offline verification passed 1,295 base tests (three optional-provider modules
skipped) and 1,368 with the approved Ollama extra, including 86 added cases.
Ruff lint/format, source/wheel build and isolated wheel execution passed in both
variants. Tests cover every scalar/collection field, wrong/unknown/duplicate IDs,
catalog/source/schema binding, null/empty handling, Unicode/CP1252, bounds, snapshots,
safe errors, cancellation identity and unchanged SQLite bytes. The unchanged
16-case synthetic evaluator made zero model calls, zero replay events and matched
backup/restore. Its labels and new contract fixtures remain assistant-authored,
without independent human review. CI uses offline fixtures/mock transports only.
