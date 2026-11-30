# Budgeted local quote-ID extraction

`jobs quote-extraction-local` connects the experimental quote-ID contract to the
approved local Ollama adapter. It requires `--ollama`, configured `ollama` settings
and an explicit persistent `inference_budget`. The separate `jobs quote-extraction`
catalog/fixture command retains its inference-free behavior. See
[the wire contract](QUOTE-EXTRACTION.md) for catalog and evidence rules.

This integration has been checked with mocked SDK/HTTP responses and synthetic
temporary databases. No live model was invoked for this increment. Compatibility,
latency and semantic extraction quality on an installed model remain unvalidated.

## Explicit activation

Use the already approved optional extra and an already installed local model. No
model is downloaded. Keep the normal validated profile, watchlist and database
configuration, and explicitly configure a disposable trial, for example:

```yaml
ollama:
  model: YOUR_ALREADY_INSTALLED_LOCAL_MODEL
  base_url: http://127.0.0.1:11434
  num_ctx: 8192
  seed: 0
extraction:
  max_span_hints: 64
  max_input_bytes: 65536
  max_output_bytes: 131072
  max_output_tokens: 1024
  timeout_seconds: 90
inference_budget:
  schema_version: 1
  window_id: manual-quote-trial-1
  max_calls: 1
  max_reserved_output_tokens: 1024
```

```text
uv run --locked --offline --extra ollama career-intelligence jobs quote-extraction-local --config conf/quote-trial.local.yml --job-id JOB_ID --ollama
```

These are instructions, not a record of an executed model trial. `--offline`
controls dependency resolution; an explicitly permitted invocation contacts the
configured local server. `--revision NUMBER` selects a stored historical revision.
No cache, fixture fallback, retry, scheduling, cloud service, profile sharing or
automatic review is introduced. Existing endpoint and tracing restrictions apply.

## Reservation and failure behavior

The workflow privately snapshots the selected source revision, settings, limits
and full budget policy. It builds the same source-only catalog and request as the
fixture mode. Oversized input and an empty catalog stop before reservation or SDK
access. An empty catalog is an operation guard, not a decision about the job.

Every invocation creates a fresh persistent budget gate of kind `extraction`.
One attempt and the requested output ceiling are reserved atomically before SDK
loading or provider preflight. There is no writer lock across inference. Quotas
are shared with native extraction and matching by database/window; the full policy
is frozen on first committed use. No automatic reset, refund or new window occurs.
A denied attempt can still create a policy window or perform an existing additive
budget migration, while preserving source/cache/collection state. It makes no
provider attempt.

Missing SDK, provider/preflight failures, timeout, cancellation and rejected output
retain the reservation. A returned wire response that fails catalog validation
keeps terminal budget state `returned`; returned text is not approved analysis.
The outer timeout cancels cooperative work and records cancellation, while a
provider timeout can record failure. Neither proves that an external process has
stopped. External cancellation preserves its original exception identity.

Terminal ledger-write failure remains visible as `recording_failed`; the existing
reservation stays charged and unresolved. There is no retry or fallback. As in
the existing budget protocol, a complete analysis can retain exit code zero with
a separate stderr budget warning; inspect the budget member as well as status.

## Report and trust boundary

Schema-1 scope `experimental_quote_id_local` binds the job/revision/fingerprint,
catalog, prompt, complete request, wire/resolved schemas, settings, limits and
runtime versions. `model_identity_verified` is false: a configured model tag and
hashes do not authenticate model bytes. `provider_attempts` counts reserved
protocol entries, not independently observed server generations.

`returned_text_sha256` hashes bounded valid UTF-8 returned text. The existing
schema-2 budget report separately retains provider-declared counters and raw HTTP
counter provenance. Missing, invalid or partial counters stay unknown; generated
text and requested limits never fill them. Counters do not refund quota and cost
remains null. Neither kind of hash is authentication.

Unknown IDs, stale hashes, malformed/extra/approval/score fields or unsupported
evidence reject the whole response. No text repair, partial result or automatic
native fallback occurs. Exact resolution preserves null versus explicit-empty
collections and null confidence/reviewer/date. `review_required` remains true.
Correct IDs prove textual presence, not the semantic category or an empty claim.
No source facts, profiles, filtering, eligibility, matching or application state
are changed. This path adds only existing budget writes/migrations without
collection recovery; it does not add a cache or alter native extraction contracts.

Complete output exits zero. Operational guards/failures exit one; missing CLI or
configuration requirements exit two. Diagnostics expose fixed safe status/reason
codes and known field names rather than raw provider errors. Reports contain
source excerpts and should be saved only in ignored runtime locations.

## Verification and remaining work

Offline tests cover reservation before SDK/preflight, shared quotas, no writer
lock during awaits, cancellation, timeout, backup/restore, immutable source state,
snapshot mutation, safe diagnostics, strict wire rejection, HTTP size limits,
client cleanup and observed versus reserved token counts. Installed-wheel checks
exercise zero-quota rejection without loading a model. CI never invokes inference.

The ignored `data/pilot/local-quote-guards-20261130T194811Z/` demonstration uses
only a copy of a synthetic database: missing budget, zero quota, empty catalog and
oversized input all stop with zero provider attempts. Its manifest records zero
model invocations and unchanged original database/reference hashes. These guards
do not establish live model compatibility or quality. Human annotation and broader
Phase 3/6 validation gates remain pending. A real synthetic model trial is a
separate, explicitly selected operation.

Verification passed 1,324 base tests (four optional-provider modules skipped) and
1,410 tests with the approved extra, including 42 new cases. Ruff lint/format,
offline source/wheel builds and isolated base/extra wheel checks passed. The
unchanged 16-case synthetic evaluator made zero model calls; its labels remain
assistant-authored and require independent human review.
