# Opt-in private matching-proposal cache (2.5e)

`jobs match --cache` can retain a successful unreviewed proposal and revalidate it
on a later identical request. This is separate from source-only extraction caching:
proposal quotes, rationales and notes can contain candidate information. Storage is
disabled by default. Adding `--cache` explicitly selects local persistence in the
configured ignored database; it does not authorize profile transmission or review.

## Disposable fixture replay

Use the public synthetic profile, posting and disposable settings described in
[the matching guide](MATCHING.md) and [proposal guide](MATCHING-PROPOSALS.md):

```text
uv run --locked --offline career-intelligence jobs match --config conf/matching-demo.local.yml --job-id JOB_ID --policy conf/matching.example.yml --response-fixture tests/fixtures/matching/proposal.json --cache
```

The first valid response is stored. Repeating the command can produce `hit`, with
zero current provider attempts. Fixture bytes are still read once and hashed on a
hit (`fixture_reads: 1`): deleting/changing the fixture cannot silently reuse an
unbound response. Replay performs no inference or profile transmission. Without
`--cache`, existing proposal output and read-only behavior remain unchanged.

`--refresh-cache` requires `--cache` and explicitly recomputes/replays instead of
using a hit. A failed refresh leaves the previous successful response unchanged.
`--template` and `--review` reject cache options: neither reviewed assessments nor
approval metadata are stored through this workflow.

## Explicit local Ollama mode

The [local matching consent gate](LOCAL-MATCHING.md) still requires a configured
loopback model, `matching_local.share_profile: true` and the exact scalar-field
allowlist. These remain disabled in shipped settings. With those independently
chosen settings, cached local matching also requires an explicitly declared model
digest:

```text
uv run --locked --offline --extra ollama career-intelligence jobs match --config conf/matching-demo.local.yml --job-id JOB_ID --policy conf/matching.example.yml --ollama --cache --model-revision YOUR_64_HEX_MODEL_DIGEST
```

The digest must be 64 lowercase hex characters, optionally prefixed `sha256:`.
It is an operator declaration, not verified model identity. Keep it current when
the installed model changes; a stale declaration can reuse stale interpretations.
Hits perform no preflight, HTTP request or SDK generation. Runtime-version binding
can invalidate a hit after dependency changes. No model is downloaded.

Current consent, field resolution and input-byte checks precede cache lookup.
Disabled sharing returns `profile_sharing_disabled`, even if a cache entry exists.
Unsupported references to unshared fields reject the entire response. A cache flag
or model digest grants no new permission to transmit private data. Validation here
used synthetic profiles only; no live private-profile inference was performed.

## Identity, snapshots and validation

Version-1 cache identity/evaluator contracts bind:

- job ID, immutable revision number and source fingerprint;
- a full canonical profile snapshot and full matching-policy contents, including
  unshared facts, weights, confidence/coverage gates and rubric definitions;
- the complete serialized request and response schema, proposal-result schema,
  prompt version and every matching input/output/time/hint/token limit;
- relevant installed runtime versions and fixture bytes, or all configured local
  model/transport/sharing settings plus declared model digest.

The full cache profile digest is separate from legacy review/filter hashes; adding
an unknown profile field cannot silently redefine those older contracts. Inputs
are snapshotted across awaits, including mutable nested lists/dictionaries. Limits
are revalidated before bounded reads. No writer lock spans inference.

Every hit re-enters the same strict JSON/schema/evidence validator against the
current source/profile/policy. All dimensions and notes are validated, including
dimensions excluded by scoring. Unknowns remain null and explicit empty notes
remain empty. Any unsupported evidence rejects the entire draft. Bad cache shape,
size, binding or response hash refuses reuse without automatic provider fallback.
Only a complete grounded response can be stored; failed/cancelled output is not.

The validator confirms quote/path presence, not semantic correctness of a rating,
confidence, rationale or recommendation. The returned envelope and draft retain
`review_required: true` and null reviewer/date fields. No global score, verified
candidate fact, eligibility decision or approved review is produced. Actual local
review is still required before deterministic scoring or ranking.

## Outputs and failures

Cached mode adds a version-1 envelope with `cache_key`, `model_revision`,
`cache_status` and the normal version-2 proposal `result`. Uncached formats and
prompt/response contracts are unchanged. Configured local budgets retain their
outer version-2 envelope. Cache statuses are:

| Status | Meaning |
| --- | --- |
| `bypassed` | Consent/input gates prevented cache access |
| `not_stored` | Attempt/replay was not a cacheable complete result |
| `hit` | Current validator accepted the bound cached response |
| `stored` / `existing` | New success committed, or a concurrent first success retained |
| `refreshed` | Explicit refresh replaced a derived entry after success |
| `rejected` / `unavailable` | Cache could not be reused safely; no automatic inference |
| `write_failed` | Valid draft retained, but persistence failed with a diagnostic |

Current-invocation attempt counts never copy historical work. Cache hits do not
inspect/reserve quota, update timestamps or replay provider telemetry. Misses and
explicit refreshes use the normal shared reservation gate before SDK/preflight;
exhausted/unavailable budgets make zero attempts and preserve prior entries.
Token counters cannot approve a draft or refund any charge.

Concurrent misses may both execute; the first committed success is kept unless
explicit refresh selects replacement. There is no exactly-once generation promise.
Hash/binding checks provide consistency, not authentication against a database
administrator. Diagnostics omit response text, profile values and private paths.

## Storage, compatibility and privacy

Schema 7 adds a separate `matching_proposal_cache` table with unique cache keys and
source-revision foreign keys. It stores identity hashes, successful raw proposal
response, response hash and UTC save time. It does not store the full request or
profile, but response text and hashes remain potentially personal. There is no
encryption, automatic expiry, quota on total cache size or remote tracing upload.

Source/extraction/budget reads support prior schemas 3/4/5/6 without migration.
Proposal-cache lookup on a supported legacy schema without this table returns a
miss read-only. A successful save or other normal writer migrates additively under
the existing writer lock, preserving collection state for cache/budget-only writes.
Migration failure rolls back; a valid draft can still return `write_failed`.

Backup/restore includes these potentially private responses. Keep databases,
backups, profile and exported envelopes ignored and private. The existing
[extraction-only prune command](CACHE-RETENTION.md) deliberately leaves this table
intact. Explicit [private-proposal retention](MATCHING-RETENTION.md) is available
separately through `cache prune-matching`, with preview by default and `--apply`
for a bounded deletion batch.
Do not assume purging extraction data erases candidate interpretations or backups.
No real user database or private profile was cached during testing.
