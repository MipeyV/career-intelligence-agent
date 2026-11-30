# Provider-reported token observations (2.5c)

Configured inference budgets can now retain token counts explicitly reported by
the local Ollama API. This is provider telemetry, not an independent measurement,
tokenizer estimate or proof of model quality. Actual cost remains null: no rate,
currency, local-hardware cost, price feed or claim of free inference is assumed.
The existing conservative reservations remain charged without refunds.

## Source and validation

The [official Ollama chat contract](https://docs.ollama.com/api/chat) defines
`prompt_eval_count` for prompt tokens and `eval_count` for generated response tokens.
The adapter observes those fields from the root of the bounded, nonstreamed HTTP
200 `/api/chat` response before SDK parsing/coercion. No additional endpoint or
model attempt is made. Preflight data, generated message text and LangChain's
aggregate usage are not alternative evidence for a missing raw counter.

The pinned SDK can coerce integer fields and omit partial usage when one counter
is absent. Raw observation preserves missing versus explicit zero without changing
the bytes passed to that SDK or repairing model output. Only a final `done: true`
response is usable for counters; a truncated/ambiguous/malformed HTTP envelope
records invalid metadata without inventing numbers. An incomplete/oversized/failed
HTTP response that was not fully observed has no usage observation.

| Observation status | Meaning |
| --- | --- |
| `complete` | Both counters are explicitly known |
| `partial` | Exactly one counter is known; the other remains null |
| `missing` | A completed response supplied neither counter |
| `invalid` | Protocol shape or a counter is malformed; both counts remain null |

Counts must be native JSON integers from 0 through 1,000,000,000,000. Booleans,
strings, floats, negatives, nonfinite values and larger integers are rejected.
One bad counter rejects the whole observation. Explicit zero stays zero; absence
or null is never filled with zero. Duplicate JSON keys invalidate usage instead
of selecting a favorable value. Uncollected fields such as cache-specific token
counts, durations and model-provided price suggestions are not inferred or billed.

Each observation has schema version 1, source `ollama_api_chat`, its status,
nullable input/output counters and SHA-256 of the exact bounded response bytes.
The response itself is not retained in the budget ledger. The hash supports
correlation, not authenticity or independent verification of server counters.
The operator must still trust the configured loopback daemon.

## Read the current window

Configure the existing explicit [inference budget](INFERENCE-BUDGETS.md), then use:

```text
uv run --locked --offline career-intelligence budget show --config conf/demo.local.yml
```

This remains read-only and performs no model call or implicit schema upgrade.
Budget inspection and configured budget execution envelopes now use version 2.
Usage observations do not change prompts or approve analyses. Extraction now has
a separately versioned [schema-2 diagnostic contract](EXTRACTION-DIAGNOSTICS.md);
proposal and outer cache/budget formats retain their versions. Completion reasons
are never inferred from a token counter merely reaching its ceiling. Direct Ollama
API callers receive `ProviderResponse(text, usage)`;
plain-string fixture/mock providers remain supported by domain services.

A budget execution report exposes `provider_usage`, and its historical
`actual_input_tokens` / `actual_output_tokens` fields now contain valid per-attempt
provider-reported counts. They are not independently measured physical/billable
usage. Its `usage` snapshot is still taken at reservation time, before this
attempt's completion; use `budget show` for a later aggregate snapshot.
`actual_cost` remains null in every case.

Window-level fields distinguish full totals from known subsets:

- `provider_reported_input_tokens` / `provider_reported_output_tokens` are known
  only when every reserved attempt has a valid counter for that dimension and at
  least one attempt exists. Failed, unfinished, legacy or missing observations
  prevent an unsupported complete total.
- `known_input_tokens_subtotal` / `known_output_tokens_subtotal` sum known counters
  only. They are null when none is known; a known subtotal of zero is preserved.
- `input_known_reservations` / `output_known_reservations` expose coverage, alongside
  total `calls_reserved` and `observed_usage_reservations`.
- `invalid_usage_reservations` exposes invalid observations without making them zero.
- `output_cap_exceeded_reservations` counts reported outputs above their reserved
  per-request ceiling. Per-attempt `output_cap_exceeded` is null if output is unknown.

Counters from different configured model calls are provider-defined tokens, not a
currency or a cross-model pricing metric. A missing aggregate is not replaced by
its subtotal. An empty window also has unknown reported totals, not a fabricated
measurement. Reserved call/output ceilings remain visible separately.

## Failures, cancellation and cache hits

An observation is independent of content acceptance. Counts from a completed
protocol response can remain known when the generated JSON is unsupported,
truncated (`done_reason: length`), oversized at the domain boundary, or contains
forbidden tool calls. No extracted fact or matching review becomes approved because
usage was observed. Failed/invalid content is still rejected as before.

The adapter carries observed metadata through safe provider failures and cancellation,
including cleanup failure after a full response. It preserves the original asyncio
cancellation object/type so configured timeouts still work. Concurrent generations
use per-invocation capture objects; no global mutable usage context is shared.
Existing local routing, no-retry, no-trace, HTTP-size and pinned-client cleanup
constraints remain covered by offline tests with the real pinned SDK and mocked HTTP.

Only a successfully recorded completion persists its observation atomically with
the terminal state. A recording failure keeps the valid in-memory report but leaves
the committed charge with unknown persistent usage; it never refunds or pretends
the database was updated. Same terminal-state/observation replay is idempotent.
Changed observations cannot overwrite or backfill a terminal record automatically.

Cache hits have no current model attempt and no current provider observation.
Historical counts are not copied out of cached model text or charged again. A miss
or explicit refresh can record a new observation under its new reservation. Output
counts smaller than a ceiling do not free quota; reported overruns are exposed
without silently changing the window's fixed reservation policy.

## Migration and limits

Schema 6 adds nullable usage columns to reservation rows. Existing schema-5 charges,
states and policies remain intact, with unknown observations. Source/cache reads
support schemas 3/4/5/6 without migration; schema-5 budget inspection also remains
read-only and does not infer usage from reserved ceilings. Normal writers or
eligible reservations migrate additively under the existing writer lock. Partial
or failed migration rolls back/refuses inference. No lock spans the provider await,
and budget-only writes do not change collection-run/source/filter state.

Backup/restore preserves observations, unknowns and charges. Usage shapes and
bounded integer/provenance fields are checked before SQL aggregation; malformed
rows do not produce favorable totals or new unaccounted attempts. There is one
observation per reservation, no retry/backfill/pruning and no raw request, profile
or response text in this ledger. Databases/backups remain potentially private and
must stay ignored. Default installation still excludes the optional Ollama SDK.

Validation uses public synthetic data, mocked HTTP and the pinned optional client.
No live inference, private-profile transmission, model download, paid service,
price lookup or independent hardware/tokenizer measurement was performed. Usage
provenance does not validate semantic extraction/matching quality. Actual pricing,
budget-ledger retention and private-proposal retention remain separate planned work. Private proposal
caching has a separate [opt-in contract](MATCHING-CACHE.md).
Explicit [extraction-cache pruning](CACHE-RETENTION.md) never deletes these observations or charges.
