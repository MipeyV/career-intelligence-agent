# Opt-in extraction cache (2.5a)

`jobs extract --cache` stores successful, structurally validated and source-grounded
extractions in local SQLite. Subsequent matching requests revalidate the cached
response through the normal extraction service, without calling the provider.
This does not authenticate a review, prove semantic correctness or improve measured
model quality. Extraction still cannot modify source facts or candidate profiles.

This workflow caches source-only extraction. Separately opt-in
[private matching proposals](MATCHING-CACHE.md) have their own table and bindings;
reviewed assessments, rankings and compensation remain uncached. Per-request limits
remain enforced; configured [inference reservations](INFERENCE-BUDGETS.md) now bound
shared attempt slots and requested output ceilings. Separate
[provider observations](PROVIDER-USAGE.md) can record current attempts; cache hits
never replay or charge historical counters. Cost remains unknown.

## Disposable offline example

Create ignored `conf/cache-demo.local.yml` using public examples and a disposable
database:

```yaml
schema_version: 1
profile_file: profile.example.yml
companies_file: companies.yml
database_path: ../data/cache-demo/jobs.sqlite3
```

Persist the public fixture, list its jobs, and replace `JOB_ID` with the Research
Engineer ID:

```text
uv run --locked --offline career-intelligence collect --config conf/cache-demo.local.yml --fixture tests/fixtures/greenhouse/initial.json --persist
uv run --locked --offline career-intelligence jobs list --config conf/cache-demo.local.yml
```

```text
uv run --locked --offline career-intelligence jobs extract --config conf/cache-demo.local.yml --job-id JOB_ID --response-fixture tests/fixtures/extraction/initial-response.json --cache
```

The first successful invocation reports `cache_status: stored`; repeat it to get
`hit`. The cached mode emits a version-1 envelope with `cache_key`, the declared
`model_revision` (null for fixtures), `cache_status` and the normal extraction
`result`. That nested result now uses extraction schema 2 with safe diagnostics;
the cache envelope stays version 1. Without `--cache` and without a configured
inference budget, the command emits that normal top-level result and does not write
to SQLite. Full result-schema binding means older keys do not match this version;
old entries stay retained without automatic refresh or inference. See
[the diagnostic compatibility notes](EXTRACTION-DIAGNOSTICS.md).
Configured Ollama budgets add an outer budget envelope and persist reservations
only on misses/refreshes, never on hits. See [the budget guide](INFERENCE-BUDGETS.md).

`result.provider_attempts` counts attempts in this invocation: one for a miss or
explicit refresh, zero for a hit, input-limit rejection or cache failure before
provider execution. Reading and hashing a fixture is still required on a hit;
the cache never substitutes an old fixture response when that file is missing,
unreadable or oversized. Identical fixture bytes at a different path can reuse a
result; changed bytes cannot, even when the path or parsed JSON is unchanged.

To request another attempt explicitly:

```text
uv run --locked --offline career-intelligence jobs extract --config conf/cache-demo.local.yml --job-id JOB_ID --response-fixture tests/fixtures/extraction/initial-response.json --cache --refresh-cache
```

Refresh bypasses lookup and replaces that derived cache entry only after a new
complete grounded response. Failed/invalid/timed-out/cancelled attempts do not
replace an existing success. The cache is replaceable derived data, not an immutable
history of all model runs; collected source revisions remain immutable.

## Local Ollama selection

Cached local inference additionally requires `--model-revision` containing a
64-character lowercase SHA-256 digest, optionally prefixed with `sha256:`. Supply
the installed model digest from your trusted local installation, alongside the
existing explicitly configured model and loopback endpoint:

```text
uv run --locked --offline --extra ollama career-intelligence jobs extract --config conf/demo.local.yml --job-id JOB_ID --ollama --cache --model-revision YOUR_64_HEX_MODEL_DIGEST
```

This value is an operator declaration: the cache does not contact Ollama to verify
it. A mutable model tag alone is insufficient. Update the digest when the installed
model changes, and refresh when appropriate; an incorrect unchanged declaration
can reuse an old result. Hits perform no preflight/inference, so they do not prove
that the daemon/model is currently available or unchanged. No model download,
remote inference or private-profile sharing is enabled. Existing local endpoint,
tracing suppression, size bounds and client cleanup remain in force on attempts.

## Identity and validation

Cache identity/evaluator version 1 binds:

- Job ID, selected revision number and source fingerprint. A return to historical
  content in a later revision has a different identity; historical selection is explicit.
- Full provider request: system prompt, content including hints, response schema,
  output-token setting, prompt version and extraction-result schema.
- Every extraction limit, provider kind and relevant installed package versions.
- For fixture replay, the bounded snapshotted response bytes and fixture byte limit.
- For Ollama, all configured endpoint/model/context/seed/HTTP settings, provider limits
  and the normalized declared model digest.

Inputs are snapshotted across awaits. Request/provider hashes, rather than duplicate
request text or configuration, are stored in the identity. Source-only extraction
does not depend on profile preferences, so profile edits do not invalidate it.
Contributors must bump the cache evaluator version when changing adapter defaults
or validation semantics not otherwise represented by those hashes.

Every hit passes response-size, strict JSON/schema and exact source-span validation
again. Unsupported evidence discards the whole extraction. Checksums detect ordinary
cache damage; they are not signatures or protection from a malicious database writer.
Textual evidence establishes presence, not semantic entailment. No cached output is
automatically trusted as an eligibility, matching or compensation review.

## Persistence, failures and concurrency

Schema 4 adds only `extraction_cache`, with a unique request key and a foreign key
to its job revision. Each row contains bounded response text (at most 1 MiB), identity,
response hash and a UTC storage timestamp. The cached response is model output,
stored only after successful validation; raw failed responses and provider diagnostics
are not retained. Keep runtime databases/backups ignored and private. There is no
encryption, automatic expiry or total database-size cap. Explicit bounded
[cache pruning](CACHE-RETENTION.md) is available separately; it preserves source
history, reservations and provider counters.

Version-3/4/5/6 databases stay readable by source queries and unbudgeted uncached
extraction without an implicit write. The current schema is 7, adding a separate matching-proposal cache after nullable
provider observations and the schema-4 extraction cache table. A cache save, eligible budget reservation or
normal collection writer migrates additively. Version-1/2 databases still require
their normal writer migration.
Failed migration rolls back. A cache-only writer does not mark collection runs as
interrupted or change source/filter/application state. SQLite backup/restore includes
the cache; restoring a backup remains an operation into a new file.

No writer lock spans a provider await. Two simultaneous misses can both execute;
this is not an exactly-once inference guarantee. By default the first committed
success wins the single cache row. An `existing` result reports that another writer
won; the returned fresh extraction may differ from the cached response. Explicit
concurrent refreshes use the last successful commit. There is no favorable selection,
automatic retry or background processing.

| Cache status | Meaning |
| --- | --- |
| `bypassed` | No eligible cache request was constructed, for example input limit or fixture-read failure |
| `not_stored` | A miss/refresh attempt did not produce a complete grounded extraction |
| `hit` | Cached output passed the current extraction validator; no provider attempt |
| `stored` / `existing` | Fresh success was inserted, or a concurrent success already owns the key |
| `refreshed` | Explicit refresh saved a new success under the request key |
| `rejected` | Cache integrity, response schema or evidence failed; no provider fallback |
| `unavailable` | Cache could not be read safely; no provider fallback |
| `write_failed` | Fresh extraction succeeded but could not be retained; source facts are preserved |

Rejection/unavailability emits a safe diagnostic and exits 1 with no extraction.
Use explicit refresh to recompute/repair a rejected entry after resolving its cause.
A write failure retains the successful extraction, emits a cache diagnostic and
exits 0; it does not claim persistence. Invalid configuration/flag combinations
exit 2. Cache diagnostics never contain raw responses or request text.

Validation uses public synthetic fixtures and mocked local providers. Default CI
performs no live source/model calls. Independent annotation review, real-world model
quality, pricing and automatic retention remain pending. Private proposals
now have their own opt-in cache. Shared reservation budgets are implemented separately.
