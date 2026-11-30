# Distributed extraction passages — 2026-11-30

The previous [diagnostic trial](EXTRACTION-DIAGNOSTICS.md) exposed a structural
input limitation: with 12 token hints, title/location consumed all but zero or two
description words. Prompt `job-extraction-v3` introduces a separate deterministic
passage selector for extraction. This addresses hint allocation; it does not
establish a cause for prior model failures or validate their interpretations.

## Selection contract

Only the original `title`, `location` and `description` fields are inspected.
There is no candidate data, keyword/rubric scoring, taxonomy or inferred fact.
The unchanged complete fields remain in the request and remain the authority for
all evidence, including quotations that are not selected hints.

- A zero `max_span_hints` disables hints. The default remains 64, bounded 0–256.
- Sentence punctuation (`.`, `!`, `?` before whitespace/end) and line breaks define
  candidate boundaries. This is a simple deterministic boundary rule, not a
  language-aware sentence parser. Outer whitespace is trimmed by offset only.
- Units longer than 512 Unicode code points split at whitespace-delimited word
  boundaries. Internal whitespace and original text are preserved. An unbroken
  word longer than 512 is omitted from hints, never cut or removed from the source.
- At most one passage from the title and one from the location provide context.
  They use the first usable bounded passage, not all of the field's words.
- A usable description gets at least one slot, even with a total quota of one.
  Other slots reserve the available context hints; the remainder goes to the
  description. Missing/empty/unusable context consumes no slot.
- If only one description slot is available, select its first candidate. Otherwise
  sample candidate indices evenly from first to last, rounding indices down.
  Return selected description passages in source order, then available context.
  Fewer candidates means fewer hints, not filler tokens or an exhaustive claim.

Two streaming passes count and select description candidates without retaining
the complete candidate list. Work is linear in source length and retained hint
storage is bounded by the configured quota. Offsets use Python Unicode code points,
not bytes or UTF-16 units. Every hint is an exact nonblank original substring.
Passages may divide a qualification across boundaries and sampling may miss it;
neither the boundaries nor textual presence establish semantic correctness.

Hints count toward the existing canonical ASCII-escaped input JSON byte/hash
budget. Extra hints can make an input exceed its cap; that rejects the request
before a provider attempt. Source text is never silently truncated to fit. The
512-character hint ceiling is separate from the unchanged 4,096-character maximum
for returned evidence quotes.

## Versions and boundaries

The fixed extraction system prompt and prompt version change to
`job-extraction-v3`. The native `JobExtraction` response schema is unchanged.
Extraction-result schema 2, diagnostic schema 1, cache envelope 1, configured budget
envelope 2 and database schema 7 retain their versions. The result schema's prompt
default and full request/prompt bindings change extraction cache identity; old rows
remain stored without automatic refresh, deletion, migration or fallback.

Matching still calls the original `source_span_hints` token selector with
`matching-proposal-v2`. Its prompts, input hashes, result/schema and private-cache
contracts are unchanged. No dependency, provider adapter, timeout, sharing consent,
budget reservation or whole-response validation rule changes. Collection and
deterministic services do not invoke a model. The synthetic-only live smoke script
retains its fixed fixture, disposable database and explicit `--live` gate.

## Verification and controlled follow-up

Offline synthetic tests cover allocation starvation, tiny/zero/maximum quotas,
start/middle/end selection, Unicode/combining characters/CRLF/repeated text,
word/character boundaries, oversized tokens, unknown/empty context, input bytes and
hashes, unselected valid evidence, old cache retention and matching compatibility.
Mock/fixture success is a contract check, not an annotation of model quality.

The controlled follow-up reuses only the two public revisions from the previous
trial, in a new isolated copy. The explicitly scoped window
`real-pilot-20261130-passages-v3` allows two attempts with 4,096 output tokens
reserved in total. The installed `qwen2.5-coder:7b` digest still matches
`dae161e27b0e90dd1856c8bb3209201fd6736d8eb66298e75ed87571486f4364`.
Context 8,192, seed 0, output cap 2,048, 60-second deadline, 12-hint setting and byte
limits match the previous trial. Only the extraction prompt/hint selector change.
No new source collection, private-profile inference, model download or trace
upload is enabled. Copied historical charges are not additional model calls.

| Posting ID | Previous title / location / description hints | New title / location / description hints | New input bytes | Selected description characters / full length |
| --- | --- | --- | --- | --- |
| 5183051008 | 9 / 3 / 0 | 1 / 1 / 10 | 12,729 | 707 / 10,884 |
| 5115935008 | 7 / 3 / 2 | 1 / 1 / 10 | 10,167 | 840 / 8,353 |

These passages include beginning and end positions, with intermediate sampling;
they do not cover every character, relevant requirement or semantic category.
The full descriptions are unchanged and still supplied. Staff posting 5442680008
again receives zero attempts. The pilot's human review remains pending.

| Posting ID | Outcome | Diagnostic | Reported input / output tokens | Seconds including CLI startup |
| --- | --- | --- | --- | --- |
| 5183051008 | `ungrounded_evidence` | `evidence_mismatch`, `required_qualifications` | 2,915 / 969 | 29.756 |
| 5115935008 | `timeout` | No finer diagnostic | unknown / unknown | 61.413 |

The first response passed completion/JSON/schema checks but failed source evidence;
the entire result remains rejected. Failed generated text is not retained, so the
incorrect quote/offset is unknown. The second attempt reached the cooperative
60-second client deadline; this does not establish whether server-side work stopped
immediately, its token use, or the quality of any unreturned response. No retry,
larger timeout, output repair or favorable replacement was made.

The new budget states are `returned` and `cancelled`; both remain charged, with
two calls and 4,096 output-ceiling tokens reserved. `returned` is not accepted
evidence, and cancellation does not refund quota. One of two attempts has provider
observations: known subtotals are 2,915 input / 969 output tokens, while complete
totals and costs remain unknown. Counters are provider declarations, not independent
or billable measurements. Neither response produced a successful cache entry.

Both original database hashes and budgets were verified unchanged. Every source/
decision table matched, historical cache/ledger rows were preserved, and the trial
database matched both its backup and restored copy. The larger-output v2 results
remain recorded separately; they are not replaced by this trial. A preliminary
preparation-script attribute error stopped before inference; its abandoned copy
has no new reservations and is retained separately.

Ignored artifacts are in `data/pilot/passages-20261130T162038Z/`: a local README,
manifest, per-case results, summaries, configuration and database/backup/restore.
Neither model/source runtime payloads nor databases enter Git. The selector now
provides distributed passages, but this trial produced no accepted extraction and
does not demonstrate improved model quality, latency or semantic interpretation.
Review/annotation of public source cases remains the next quality gate; do not
retune labels or take additional live attempts to turn this record into a success.

Offline validation passed 1,130 base tests (three optional modules skipped) and
1,203 with the approved Ollama extra, including 22 added cases. Ruff lint/format,
source/wheel build and isolated installed-wheel checks passed in both variants.
The native response schema was compared with the merged baseline and matched;
the legacy matching selector/source were also compared and remained unchanged.
The unchanged synthetic 16-case evaluator made zero model calls, produced zero
replay events and matched backup/restore. Its labels were authored by the coding
assistant; independent human review is pending. CI remains offline/mock-only.
