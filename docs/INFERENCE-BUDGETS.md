# Persistent inference reservations (2.5b)

An optional `inference_budget` policy in settings limits configured CLI Ollama
attempts across extraction and matching. Limits are shared by database and named
window, persist across processes/restarts and are checked before provider execution,
including SDK loading and model preflight. Cache hits and deterministic operations
require no reservation. The budget does not enable inference or profile sharing.

These are reserved attempt/output-ceiling counters, not measured model usage or a
monetary spending cap. Separate [provider-reported token observations](PROVIDER-USAGE.md)
can now supply nullable input/output counts; cost remains null. Input,
reasoning, runtime and monetary costs are not inferred from the requested output
ceiling. Existing per-request byte, time, context and output limits still apply.

## Configure an explicit window

Add this synthetic example to ignored demo settings after following the public
fixture setup in [the cache guide](EXTRACTION-CACHE.md):

```yaml
inference_budget:
  schema_version: 1
  window_id: synthetic-demo-v1
  max_calls: 4
  max_reserved_output_tokens: 16384
```

Both caps are required nonnegative integers; zero prevents eligible attempts.
`max_calls` is bounded to 1,000,000 and the output ceiling to 1,000,000,000,000.
The window ID is at most 64 lowercase alphanumeric/hyphen characters. The example
is not a proposed personal resource policy. Omitted/null configuration retains
the existing unbudgeted behavior.

Inspect without calling a model or writing to the database:

```text
uv run --locked --offline career-intelligence budget show --config conf/cache-demo.local.yml
```

`usage` reports configured/recorded caps, `calls_reserved`,
`output_tokens_reserved`, policy hash and `not_started`, `active` or
`policy_mismatch`. A missing database or supported legacy database without a budget
ledger reports `not_started` without creating/upgrading it. Configuration must still
be valid; no policy produces a configuration error. Inspection does not start a window.

For explicitly selected local extraction, also configure the installed local model
and loopback endpoint in that same demo settings file, then use:

```text
uv run --locked --offline --extra ollama career-intelligence jobs extract --config conf/cache-demo.local.yml --job-id JOB_ID --ollama
```

That command can invoke the configured local model; no live command was used to
validate this increment. Mocked public synthetic cases exercise the integration.
Cached extraction additionally requires its existing declared `--model-revision`.
Matching still requires `matching_local.share_profile: true` and the exact field
allowlist: a budget is not consent to share a private profile. All previous no-trace,
loopback-only, no-retry and response-size/client-cleanup constraints are preserved.

## Reservation semantics

Each eligible attempt reserves one call slot plus the request's
`max_output_tokens` before any provider execution. A 4,096-token ceiling reserves
4,096 even if the provider returns a short response. The independent caps are
inclusive; an attempt that would exceed either cap is refused atomically.

The first eligible use records the full policy, even if the zero/insufficient cap
denies the attempt. The application never changes that window's caps in place.
Editing limits under the same ID produces `policy_mismatch` and blocks inference;
restoring the recorded policy preserves its existing charges. Choosing a new
explicit window ID starts a separate budget and retains previous records. There
is no automatic daily reset, calendar interpretation or expiry. Different database
files have separate ledgers; this is not a quota for every client of the daemon.

All reservations remain charged after timeout, provider/preflight/missing-extra
failure, invalid/unsupported output, cancellation or process termination. A crash
after reservation but before actual work can therefore consume a slot. There is
no automatic refund or retry because actual work may be unknown. This is deliberately
conservative accounting of authorized ceilings, not an assertion that generation ran.

Reservation states are `reserved`, `returned`, `failed` or `cancelled`.
`returned` means provider text was returned, not that it passed schema/evidence
checks. A process ending without completion leaves `reserved` charged. Completion
is idempotent for the same terminal state; no terminal state can be changed to
refund quota. If completion recording fails, the response/failure is preserved,
the report says `recording_failed`, and the committed reservation remains charged.

The ledger stores an ID, window, operation kind, full-request SHA-256, output cap,
state and UTC timestamps. No request body, posting/profile text, raw output,
credential or price claim is recorded there. Schema 6 also retains nullable,
strictly validated provider counters and response hashes, separately from ceilings. Hashes and fixed policies
provide local consistency checks, not signatures or protection from a database
administrator. Keep databases/backups ignored and private. There is no ledger
pruning or automatic retention management yet.

## Execution results and errors

With a policy configured, Ollama extraction/matching returns a version-2 envelope:
`budget` contains the policy binding, reservation ID, state/reason, reserved cap and
a usage snapshot at reservation time; `result` contains the normal extraction,
matching proposal or cache envelope. Per-attempt actual input/output fields contain
valid provider-reported counters when available; cost remains null. The usage
snapshot predates this completion. Use version-2 `budget show` for current coverage,
known subtotals and totals only when all reservations have the relevant counter.
These observations do not refund quota or independently measure billable usage.

Without a policy, and for fixture replay/manual reviewed assessment/discovery,
the existing top-level result is retained. No inference is introduced by
`budget show`, collection, filtering, eligibility, rankings or compensation.

| Budget state | Meaning |
| --- | --- |
| `not_used` | No eligible provider request, for example cache hit, input limit or disabled profile sharing |
| `reserved` | Durable charge committed; completion remains unknown |
| `returned` / `failed` / `cancelled` | Provider execution phase ended; charge remains |
| `exhausted` | Call/output ceiling would be exceeded; zero provider attempts |
| `unavailable` | Policy mismatch, invalid request or storage failure prevented reservation; zero attempts |
| `recording_failed` | Attempt was charged, but its completion could not be persisted |

Exhaustion/unavailability produces `budget_exhausted`/`budget_unavailable` in the
extraction/proposal result, `provider_attempts: 0`, safe stderr diagnostics and exit 1.
Deterministic discovery/reporting remains usable when an inference budget is
exhausted or its ledger is unavailable. Invalid settings still require correction.
A completion-recording failure keeps the normal extraction outcome/exit status,
with a budget diagnostic; it never claims a successful ledger update. No provider
details, request text or private profile values enter budget diagnostics.

## Cache, migration and API scope

Hits are revalidated before reuse and do not reserve, inspect or mutate the budget
ledger. They can succeed with no remaining quota or an unavailable ledger, because
no model attempt occurs. A miss/explicit refresh must reserve normally. Budget
denial never replaces an old successful cache response, and cache failure cannot
trigger automatic inference. Budget configuration is outside cache/model request
identity. The two new failure statuses extend the extraction result schema; its
schema hash changes, so older cache keys do not match this version. Existing rows
are retained, and any new attempt is subject to the selected policy.

Schema 5 adds `inference_windows` and `inference_reservations`. Existing source and
cache queries retain schema-3/4/5/6 read-only compatibility; a normal writer, cache save
or eligible reservation migrates additively under the writer lock. Failed migration
rolls back. Budget-only writers preserve collection-run/source/filter state. Backup/
restore includes the ledger and therefore preserves charges and unfinished attempts.
Schema 6 adds nullable provider-usage columns without backfilling old reservations.
Schema-5 inspection remains read-only with unknown usage. Completion observations
are immutable; cache hits never replay historical counts. See [the usage contract](PROVIDER-USAGE.md).

The reservation transaction and unique IDs prevent concurrent overdraw; the ledger
is the source of reserved totals. No writer lock spans a provider await. Busy/broken
storage refuses a new attempt rather than proceeding unaccounted. There is no
exactly-once model execution or automatic recovery/refund of abandoned reservations.

The provider wrapper depends only on a gate protocol. CLI workflows supply the
persistent gate; Python API callers must explicitly pass a fresh single-use gate
per invocation. Direct provider calls and the separately opt-in synthetic smoke
script do not load settings or silently participate in this database budget.
No queue, scheduler, dependency, service, model download or live private-profile
call is introduced. Explicit [cache pruning](CACHE-RETENTION.md) never changes
charges or provider observations. Opt-in [matching-proposal cache hits](MATCHING-CACHE.md)
also skip quota and historical telemetry; misses/refreshes retain current consent
and reservation gates. Pricing, ledger retention and real-world model
quality measurement remain planned; synthetic annotations still need human review.
