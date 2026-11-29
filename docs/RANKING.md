# Compare reviewed opportunities (2.3d)

`jobs rank` recomputes matching from selected local reviews and current stored
revisions, then compares only scores based on the same included dimensions. It is
offline and read-only: no model, profile sharing, collection, notification or
application action is invoked. Scope is `selected_reviewed_opportunities_only`.
This ranks configured fit, not hiring probability or legal eligibility.

## Select reviews explicitly

Prepare a [matching review](MATCHING.md) for each desired opportunity. All selected
reviews must bind to the same current profile and the full policy supplied here.
Repeat `--review` for each file, for example:

```text
uv run --locked --offline career-intelligence jobs rank --config conf/matching-demo.local.yml --policy conf/matching.example.yml --review data/matching-demo/first.local.yml --review data/matching-demo/second.local.yml
```

Those files are locally reviewed documents, not proposal envelopes or generated
unreviewed drafts. `jobs rank` does not complete or approve them. The
[two synthetic postings](../tests/fixtures/greenhouse/ranking.json) are available
for a disposable demonstration with separately prepared reviews; no runtime review
files or candidate facts are shipped. With the example equal-weight policy, a
review covering only one dimension remains insufficient and unranked.

Each file uses the existing 1 MiB safe-YAML boundary and strict matching schema.
At most 64 files are accepted per invocation, before any file/database access.
The operation therefore selects only supplied opportunities, not every job in the
database. All dimensions/evidence are reevaluated using deterministic code;
unreviewed envelopes/drafts and extra precomputed global-score fields are rejected.
Reviewer metadata remains a declaration, not authentication: the command cannot
detect whether someone fabricated metadata without performing actual local review.

## Comparison groups, unknowns and ties

Only included dimensions (positive weight and sufficient declared confidence)
form a comparison basis. Two assessments with the same weight coverage but
different included dimension names are not comparable. Grouping requires the
exact same included set under the same policy/profile. No cross-group/global
rank is produced, and group display order expresses no preference.

Within each `comparison_groups` entry:

- `included_dimensions`, `coverage` and `comparison_group_id` identify the basis;
- `members` carry recomputed assessments, source title/location/application link,
  original input index and `rank_within_group`;
- scores sort descending at the published six-decimal precision;
- equal published scores share competition rank (1, 1, 3), with job ID used only
  for stable display order, never confidence as a hidden tiebreaker.

Coverage/confidence eligibility for a score is still calculated before rounding
by the matching service. Ranking deliberately treats equal published scores as ties;
differences hidden below that precision do not create distinct ranks. A rubric's
linear score and reviewer confidence remain conventions, not calibrated outcomes.

Valid insufficient-coverage assessments remain in `unranked`, with null overall
score and their unknown dimensions/evidence visible. Missing pay remains unknown;
it is never silently filled with zero or used to exclude an opportunity. A complete
result with no ranked members is valid if every selected review is insufficient.

## Freshness and isolated issues

Current revisions for all selected job IDs are read together in one read-only
query, so one batch does not mix separate per-job reads across collection updates.
The result records the selected revisions/fingerprints in each assessment; another
collection can of course make a result stale afterward. Historical reviews are
not accepted for a current ranking and no older favorable assessment is substituted.

All documents for a duplicated internal job ID are refused, including a valid
review paired with a stale one. Deliberately select one current review per job;
the command does not pick the highest score or merge their judgments. Different
vacancies remain separate even if their content is identical.

Per-input failures are listed in `issues`, in argument order, with a zero-based
`input_index` and safe code: `invalid_review`, `duplicate_job`, `stale_profile`,
`stale_policy`, `stale_revision`, `job_unavailable` or `assessment_rejected`.
No filename, exception text or rejected private annotation is echoed. Valid inputs
still produce assessments/groups when another input is rejected. Use the existing
`jobs match --review` command to inspect an individual rejected assessment locally.

| Result | Meaning | Exit code |
| --- | --- | --- |
| `complete` | Every selected review accepted, including unranked ones | 0 |
| `partial` | At least one accepted review and at least one issue | 3 |
| `failed` | No selected review accepted | 1 |
| Configuration/invocation error | Invalid policy or file-count arguments | 2 |
| Storage failure | Database unavailable/incompatible/unreadable | 1 |

The JSON report has schema/ranking version 1, profile/policy hashes and a
`ranking_hash` over the full report. Argument indices/order and review provenance
are included in that hash; changing argument order can change the hash while the
score-based member order and ranks remain stable. Errors on stderr expose only
an issue count for partial/failed batches. Valid result assessments may contain
private review notes: keep exports in ignored local storage.

Eligibility, source availability, filtering and application tracking remain separate.
A high rank does not authorize applying, establish that a source is still listing
the offer, override a blocker or certify work rights. This increment adds no cache,
migration, dependency or model-quality measurement. Fixtures and review judgments
in tests are synthetic and await independent annotation review.
