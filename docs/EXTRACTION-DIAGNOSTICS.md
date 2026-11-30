# Safe extraction diagnostics and controlled trial — 2026-11-30

Extraction result schema 2 adds a nullable `diagnostic` object with schema version
1, a fixed `reason` and nullable known top-level extraction `field`. Failure status
and exit-code semantics remain unchanged. No raw exception, generated text,
unknown model key, candidate value, URL, quote or arbitrary provider metadata is
copied into the diagnostic. A complete result has no failure diagnostic.

## Boundaries and meanings

| Reason | Observed boundary |
| --- | --- |
| `generation_length` | The adapter received provider completion metadata `done_reason: length` |
| `generation_incomplete` | Provider completion metadata was not the expected stop, without a known length reason |
| `tool_calls` | Tool-call metadata was rejected |
| `non_text` | Response content could not be used as text |
| `unsupported_encoding` | The bounded HTTP transport rejected response encoding |
| `provider_invalid` | A provider output error had no recognized safe reason |
| `encoding_invalid` | UTF-8 text could not be decoded/encoded |
| `json_invalid` | Strict JSON parsing failed, including duplicate keys/nonfinite literals |
| `schema_invalid` | Parsed JSON did not satisfy the extraction response schema |
| `evidence_mismatch` | A fact/explicit-empty quote did not match its selected source field/span |
| `cache_integrity` | Stored cache metadata/content failed integrity checks |
| `cache_unavailable` | Cache lookup could not be performed safely |

Only the first rejected boundary is reported; unexamined later stages are not
declared valid. `field` is populated only for an evidence failure and is selected
from the application's extraction field names. JSON/schema failures do not expose
untrusted error paths or values. Unknown provider reasons are normalized to a
fixed fallback, never echoed. Existing input/output-size, timeout, installation,
transport and budget statuses remain available; some upstream failures still have
no finer diagnosis. No exception message is parsed to invent one.

`generation_length` records a provider declaration, not independently proven
physical truncation. Reaching a token ceiling alone never establishes this reason.
No incomplete response, missing fact or bad offset is repaired. Every failure
still rejects the entire extraction. Diagnostics cannot approve interpretations,
change source facts, refund quota or trigger retry/fallback.

The CLI includes the safe reason/field in `extraction_failed` stderr events when
available, and carries the full diagnostic in the result JSON. The native model
response schema, prompt `job-extraction-v2`, source text and request limits are
unchanged by diagnostic reporting. Known provider causes survive existing safe
exception wrapping and client cleanup; usage remains a separate metadata channel.
Matching proposal/result contracts are unchanged.

## Cache and version compatibility

The extraction-result envelope changes from schema 1 to 2; consumers must account
for the added diagnostic and new version. Existing cache and configured-budget
outer envelopes remain versions 1 and 2 respectively. Database schema stays 7.
Because extraction cache identity binds the complete result schema, older keys no
longer match this result contract. Old rows/charges remain retained, without an
automatic refresh, inference or migration. Successful current hits are revalidated
and have null diagnostics. Rejected hits preserve the actual validator reason;
lookup/integrity failures have separate fixed codes and zero provider attempts.

## Controlled real-source follow-up

The user explicitly selected a diagnostic increment and a larger-output trial
after [the first real-source pilot](REAL-SOURCE-PILOT.md). No new source collection
was performed. The same two public posting revisions were read from a new isolated
copy of the pilot database. The original database's SHA-256 and original ledger
were verified unchanged after both attempts; copied historical reservations are
copies of the old history, not additional model calls.

The installed `qwen2.5-coder:7b` metadata still matched the originally declared
digest `dae161e27b0e90dd1856c8bb3209201fd6736d8eb66298e75ed87571486f4364`.
The posting/hint input hashes matched the initial results. Native response schemas,
system prompts and prompt versions were compared against the baseline and matched.
Model tag, local endpoint, context 8,192, seed, 60-second timeout, byte limits and
12-hint setting were unchanged. Only requested output increased from 1,024 to
2,048 tokens. No model download, cloud/private-profile inference or trace upload
was enabled. The separately scoped synthetic smoke script was not changed.

The new explicit window `real-pilot-20261130-output2048` allowed two attempts and
4,096 reserved output tokens. The old two-call/2,048-token allocation was not reset
or enlarged. The Staff case again made zero attempts.

| Posting ID | Initial outcome at 1,024 tokens | New outcome at 2,048 tokens | New reported input / output tokens | Seconds including CLI startup |
| --- | --- | --- | --- | --- |
| 5183051008 | `invalid_output`, exact cause unknown | `ungrounded_evidence`; `evidence_mismatch`, `required_qualifications` | 2,730 / 1,255 | 48.112 |
| 5115935008 | `invalid_output`, exact cause unknown | `ungrounded_evidence`; `evidence_mismatch`, `required_qualifications` | 2,072 / 1,056 | 33.708 |

Both new responses passed provider completion, strict JSON and response-schema
validation, then failed source evidence validation. No complete extraction or cache
success was produced. Old failures are not retrospectively relabeled as length
failures, and no additional attempt, output repair or favorable replacement was
made. The new reservations are `returned`, meaning text returned from the provider,
not that facts were accepted. Both remain charged. Reported totals are 4,802 input
and 2,311 output tokens; all 4,096 output-ceiling tokens remain reserved, with
unknown cost. Provider counters are not independent/billable measurements.

All non-ledger database tables matched the original, and the trial database matched
its backup/restored copy. Reviewer/date fields remain null. Human interpretation
and broader extraction/model quality remain unvalidated; two exploratory cases
from one employer are not a representative quality or latency benchmark.

## Observed hint coverage and next experiment

The unchanged deterministic hint builder supplied:

| Posting ID | Title hints | Location hints | Description hints |
| --- | --- | --- | --- |
| 5183051008 | 9 | 3 | 0 |
| 5115935008 | 7 | 3 | 2 |

The two description hints cover only initial words. This exposes limited useful
coverage for long descriptions, but does not prove why the model's references
failed. Failed model response text was not retained, so the exact incorrect quote/
offset is unknown. The next separately reviewed experiment can test more useful
bounded source spans, with prompt versioning and unchanged whole-response evidence
rejection. Hints must remain source-derived text, not new facts or repaired output.
Human source/rubric review remains a gate before automatic scoring.

Ignored local artifacts are under `data/pilot/diagnostics-20261130T155254Z/`, with
`README.md`, manifest, per-case result/diagnostic JSON, hint counts, summary,
isolated database and backup/restore copies. The baseline remains under
`data/pilot/20261130T130033Z/`. Runtime data/logs and model results stay out of Git.
Default tests/CI use synthetic inputs and mock transports only.

The subsequent [prompt-v3 passage experiment](EXTRACTION-PASSAGES.md) changes the
hint selection and prompt in a separate increment. This v2 record remains intact.
