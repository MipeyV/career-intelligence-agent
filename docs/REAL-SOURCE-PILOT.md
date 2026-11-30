# One-time real-source pilot: Anthropic, 2026-11-30

This pilot exercises the existing CLI on public job data and a fresh isolated
database, using the repository's public synthetic profile and matching policy.
It is an operational observation, not a personalized recommendation or a model
quality benchmark. Human review of the three selected cases is still pending.

The later [controlled diagnostic trial](EXTRACTION-DIAGNOSTICS.md) preserves this
initial record and its budget. Larger outputs then passed JSON/schema validation
but both failed evidence validation; those results do not retroactively identify
the precise cause of the initial `invalid_output` statuses.

## Source and access scope

The [official Anthropic careers page](https://www.anthropic.com/careers/jobs)
publishes job links under `job-boards.greenhouse.io/anthropic/jobs/...`, establishing
the board token `anthropic`. Collection used the documented public list route:

```text
GET https://boards-api.greenhouse.io/v1/boards/anthropic/jobs?content=true
```

[Greenhouse's official Job Board API contract](https://docs.greenhouse.io/job-board.html)
documents public job GET access and warns that requests may be rate limited. The
pilot used one collection request, one maximum attempt, no redirects/proxies or
authentication, a 10 MiB response limit and a 40-second run deadline. No website
description scraping or application submission was used.

This verifies source attribution and a bounded one-time public API read; it does
not establish ongoing access/reuse/redistribution rights or authorize commercial
use. The reviewed token and official link are recorded as a **disabled** source in
the shipped watchlist. All 39 companies remain disabled by default. Recurring
collection and external content reuse remain separate review decisions.

## Collection and persistence

Observed interval: 2026-11-30 13:00:38–13:00:40 UTC (14:00 in Europe/Paris).

| Observation | Result |
| --- | --- |
| API expected / observed rows | 630 / 630 |
| Normalized jobs / skipped prospects | 630 / 0 |
| Source outcome / collection issues | `complete` / none |
| Initial jobs / immutable revisions / change events | 630 / 630 / 630 |
| Exact stored-snapshot replay | `replayed`, zero additional events |
| Discovery under the public example profile | 0 keep, 496 review, 134 exclude |
| Backup/restored database records | Equal |

The example profile prefers an illustrative city and Remote, targets graduate/
junior roles and has example availability in 2028. These are not the user's facts.
The filter counts are not relevance-accuracy labels, application priorities or a
reason to tune policy to obtain more favorable results. Exact snapshot replay is
not a second successful live observation or evidence of removal/reopening behavior.

The first live CLI invocation exited 1 **after successful persistence**: printing
the JSON failed with `UnicodeEncodeError` under Windows CP1252 on a character such
as `≥`. The source transaction had already committed. A failed output stream must
not be interpreted as proof that no database writes occurred.

The fix serializes model-based CLI JSON through the same ASCII-safe JSON escaping
already used by other commands. Decoding preserves the exact Unicode text; no
transliteration or source/profile/schema/hash change is made. An API-shaped replay
envelope was reconstructed from the stored raw job records and observed total;
the original HTTP response bytes were not retained. Replaying that envelope through
offline `collect --fixture` then exited 0, without another network collection.
That fixture-mode replay has fixture provenance
and is not substituted for the original live source identity. Four process tests
cover multilingual/symbol/emoji round-trips under forced `cp1252:strict`, preview/
persistence, idempotent replay and cached/uncached proposals. An installed-wheel
probe covers the same encoding boundary using a synthetic fixture.

## Three explicitly selected cases

Selection was exploratory: one Fellows program, one London research-engineering
role and one explicitly Staff role. These are not a held-out or representative
sample. Official application links identify source postings; no application was sent.

| Posting | Discovery | Local extraction |
| --- | --- | --- |
| [Fellows: ML Systems & Reinforcement Learning — 5183051008](https://job-boards.greenhouse.io/anthropic/jobs/5183051008) | `review`: uncertain role; literal Remote preference matched | `invalid_output` |
| [Research Engineer: ML / Reinforcement Learning — 5115935008](https://job-boards.greenhouse.io/anthropic/jobs/5115935008) | `review`: role and London location uncertain | `invalid_output` |
| [Staff Research Engineer: Multi-Agent Scaling — 5442680008](https://job-boards.greenhouse.io/anthropic/jobs/5442680008) | `exclude`: configured explicit Staff-title rule | Skipped; zero attempts |

A literal Remote match does not establish that work from the user's country is
offered or lawful. Eligibility, availability, locations and compensation still
need actual source/profile review. Structured source compensation remained null;
this does not mean the descriptions disclosed no pay. No salary interpretation,
degree equivalence, global matching score or approved review was fabricated.

## Local extraction trials, including failures

Only public posting fields were supplied to the already installed local
`qwen2.5-coder:7b`, with no candidate profile in extraction requests. The declared
installed digest observed via local model metadata was
`dae161e27b0e90dd1856c8bb3209201fd6736d8eb66298e75ed87571486f4364`.
Settings: loopback `127.0.0.1:11434`, 8,192 context, 60-second attempt timeout,
65,536 input bytes, 32,768 output bytes, 1,024 output tokens and 12 span hints;
prompt `job-extraction-v2`. The immutable pilot window allowed two attempts and
2,048 reserved output tokens. No retry, model download, cloud inference or trace
upload was enabled. The synthetic-only live-smoke script was not repurposed.

| Posting | Seconds including CLI startup | Reported input / output tokens | Outcome |
| --- | --- | --- | --- |
| 5183051008 | 24.314 | 2,730 / 1,024 | Rejected `invalid_output`; reservation `failed` |
| 5115935008 | 23.559 | 2,072 / 1,024 | Rejected `invalid_output`; reservation `failed` |

Both outputs reached the configured ceiling, but that observation and the safe
error status do not prove the precise cause or identify an invalid field. The raw
failed model responses were not retained. No repair, favorable replacement,
extra attempt or budget reset was performed. The window retained both charges;
API-reported totals were 4,802 input and 2,048 output tokens, with unknown cost.
These are provider declarations, not independently measured or billable usage.

Both caches remained empty. Selected source payloads and revisions stayed
unchanged, and deterministic discovery/reporting plus backup/restore remained
usable. **Zero valid extractions from these two trials does not establish general
model quality**; neither does the earlier successful short synthetic smoke case.

## Human handoff and next gate

Ignored local run folder: `data/pilot/20261130T130033Z/`. It contains the isolated
database, stored source/reconstructed replay data, CLI results, token ledger, backup/restored
copies, `pilot-summary.json` and `review/README.md`. The review folder includes each
selected normalized source text and revision/profile/policy-bound templates for
matching, eligibility and compensation. Reviewer/date fields remain null.

Runtime payloads, logs, databases, templates and model results are excluded from
the PR. Only this measured summary, the disabled source reference, the encoding
fix and synthetic regression/wheel checks are committed. Keep local copies private.

The next gate is actual human source/profile/rubric review of these cases, followed
by a separately bounded model experiment with an explicitly chosen output budget
and inspection criteria. Current evidence supports the collection/recovery path
and exposes an extraction limitation; it does not justify autonomous scoring,
recurring collection, notifications or a claim of personalized job-fit quality.
