# Offline extraction reference replay

`jobs extraction-review --review REFERENCE --response-fixture RESPONSE` validates
one explicitly selected native response file against the selected source revision,
then reports mechanical evidence differences where the local reference is known.
It makes zero model calls. This is a Phase 2 review aid, not a quality benchmark,
semantic judge, approval workflow or Phase 6 numerical evaluation.

## Run a replay

Prepare a [source-bound reference](EXTRACTION-REVIEW.md) first, then select a UTF-8 (no BOM)
file containing only the native `JobExtraction` response fields:

```text
uv run --locked --offline career-intelligence jobs extraction-review --config conf/demo.local.yml --job-id JOB_ID --review data/extraction-reference.json --response-fixture tests/fixtures/extraction/initial-response.json
```

The example response belongs to the **synthetic Research Engineer** revision from
`tests/fixtures/greenhouse/initial.json`. It is not a generic answer for real jobs.
An extraction-result, cache/budget envelope or reference document is not a native
response and fails its schema. The flag requires `--review`, never `--template`;
there are no live-provider, cache or budget options on this command.

Use `--revision NUMBER` for a historical revision. Otherwise the current revision
is selected, and stale references are refused. Full reference/schema/source and
every reference/passage quote are validated **before** accessing the response file,
including pending references. Current input bytes are checked before fixture read.

## Validation and comparison

The existing extraction validator checks current input/output limits, strict UTF-8
and JSON, native response shape and every source-evidence span. A single unsupported
fact rejects the entire response, including facts in fields the reference leaves
unknown. Rejected results have no per-field comparison or partial accepted facts.
No output is repaired and there is no retry, provider fallback or annotation change.

After complete native validation:

- `pending_review` references produce no comparison (`fields: null`), even when
  some expected quotations were filled in. They are not ground truth.
- A local `declared_review` enables comparison of its known fields, without
  authenticating the reviewer or establishing semantic correctness.
- `reference_unknown` means that reference field is null. It stays outside
  comparison, including when the response is also null. Unknown is not a negative
  label, a correct omission or an agreement.
- `response_unknown` means a known reference field has a null response. It is
  displayed for review, not converted into an accuracy penalty or rejection.
- `same_evidence` means the quote text, source field and exact offsets agree.
  Collections compare as multisets: order and unverified confidence values are
  ignored, while duplicate multiplicity and explicit-empty versus quoted state
  remain significant.
- `different_evidence` means known evidence differs. Alternative valid quotes can
  both be correct; the software does not decide their semantic equivalence.

There are no accuracy/precision/recall/fit scores, thresholds or favorable selection
of alternatives. Categories may still be wrong despite exact evidence agreement.
Comparisons never approve model output or affect source facts, profile skills,
eligibility, filtering, matching, ranking or application state.

## Snapshot and provenance

The schema-1 replay envelope has scope `fixture_evidence_comparison_only` and
comparison version `exact-evidence-v1`. Existing reference-only reports retain
schema 1; native extraction result schema 2 and all prompts/cache/budget/database
contracts remain unchanged.

The workflow snapshots revision, nested reference contents and limits before an
await. A fresh single-use fixture adapter reads at most `max_output_bytes + 1`
once, after reference/input checks. It retains those exact bytes in memory for
validation and hashing; later file replacement cannot substitute the digest.
The legacy fixture adapter retains its existing reread behavior for other commands.

The report contains:

- The existing safe reference summary and binding/document/reference hashes.
- Fixture read attempts and bytes read, a complete-byte flag and SHA-256 only
  when a complete file within the cap was read. Oversized input has no purported
  full response hash; unread/unavailable byte counts remain unknown.
- Current native validation status and fixed diagnostic codes/known field names.
- Current prompt version, input/full-request hashes, all extraction limits and
  Python/Pydantic versions. The full request binds system text, content, native
  response schema and output-token ceiling. Uninvoked fixtures have no request hash.
- Per-field states/comparisons only for complete responses with declared references.

Raw response/source quotes, reviewer names, unknown schema/error paths, filesystem
paths and exception text are not echoed. Hashes bind content; they are not
authentication or anonymization. `model_calls: 0` distinguishes fixture protocol
invocations/read attempts from inference attempts or historical reservations.

`historical_generation_verified: false` is always explicit. The current replay
request/prompt describe validation, not proof of the original response's model,
prompt, source, transport completion or generation budget. A copied file cannot
establish that historical provenance. No completion/truncation cause or usage is
inferred from file size or the configured token ceiling.

An input-limit result has zero fixture reads. An unreadable fixture uses the
shared validator's `provider_unavailable` status with no raw path/error; no model
was contacted. Invalid UTF-8/JSON/schema/evidence and size failures remain separate.
The existing cooperative timeout applies; a synchronous local file read is not a
process-level kill guarantee.

Exit 0 means native validation completed, even for pending references or evidence
differences. Exit 1 means native validation failed; exit 2 means invalid invocation
or reference. Missing database/revision remains exit 1. Stdout carries the safe
report; rejected native validation also emits a fixed stderr event. No report is
saved automatically, and no cache, ledger, migration or collection recovery occurs.
Normal linked configuration, including profile validation, is loaded as before;
no profile field is exported or sent to a model.

## Synthetic demonstration and real-source limits

Ignored local artifacts in `data/pilot/replay-demo-20261130T173110Z/` record four CLI
paths using the existing synthetic fixture and a new disposable SQLite database:

| Response/reference path | Native validation | Comparison | Exit |
| --- | --- | --- | --- |
| Valid response, pending reference | complete | pending; no fields | 0 |
| Valid response, synthetic declared quote | complete | same evidence | 0 |
| Valid alternative source quote | complete | different evidence | 0 |
| Malformed native JSON | invalid output / JSON invalid | not compared | 1 |

The synthetic declaration and expectations were authored by the coding assistant,
not independently annotated by a human and not derived from a live model trial.
One synthetic fixture collection prepared the disposable database; all subsequent
review/replay operations left its hash unchanged, and backup/restore matched.
Zero model calls and zero live collection requests occurred.

Hashes of the three real pilot databases and three reference files remained
unchanged. Real references still have null annotations/reviewer/date and pending
status. Prior failed model-response text was not retained, so those historical
payloads were not replayed or reconstructed from diagnostic envelopes. Human
annotation and model-quality measurement remain pending; the synthetic paths do
not validate real-source accuracy, speed, model choice or a changed prompt.

Offline validation passed 1,209 base tests (three optional-provider modules skipped)
and 1,282 with the approved Ollama extra, including 40 added cases. Ruff lint/format,
source/wheel build and isolated installed-wheel checks passed in both variants.
The existing synthetic evaluator ran 16 cases with zero model calls/replay events
and backup/restore equality. Test expectations are assistant-authored contracts,
not independent human annotations; the default Windows/Ubuntu CI remains offline
with synthetic fixtures and mocked provider transports.
