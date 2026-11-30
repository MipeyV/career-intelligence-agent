# Explicit bounded private-proposal retention (2.5f)

`cache prune-matching` previews one batch from the potentially private
`matching_proposal_cache`. Adding `--apply` explicitly deletes eligible entries in
that current batch. It uses the bounded retention transaction introduced for
[extractions](CACHE-RETENTION.md), with a separate fixed table selection. Existing
`cache prune` behavior and its version-1 output remain unchanged.

## Preview and apply

Use an ignored disposable database from [the matching-cache example](MATCHING-CACHE.md).
Choose an explicit cutoff; this date is illustrative, not a personal policy:

```text
uv run --locked --offline career-intelligence cache prune-matching --config conf/matching-demo.local.yml --before 2026-01-01T00:00:00Z --batch-size 100
```

Preview is the default and leaves database bytes unchanged. To apply a newly
selected batch, repeat the same arguments with `--apply`:

```text
uv run --locked --offline career-intelligence cache prune-matching --config conf/matching-demo.local.yml --before 2026-01-01T00:00:00Z --batch-size 100 --apply
```

The selected table can contain multiple profile/policy versions. The cutoff applies
to all of them in the scanned batch, rather than only the current configured
profile hash. No profile/approval inference determines which rows are old. Eligibility
is strictly `stored_at < before`, using the last successful save/explicit refresh.
Equal timestamps stay; hits never refresh age. The operator chooses the cutoff,
including any future timestamp. Naive, partial or invalid dates are refused under
the existing exact-timezone timestamp contract.

## Reports and continuation

Version-1 private reports identify `cache_kind: matching_proposals`, with `mode`,
normalized cutoff, batch size, original cursor, `scanned`, `eligible`, `deleted`,
`has_more` and nullable `next_cursor`. No raw proposal, candidate quote, profile value
or per-entry listing is read for this report. Hash cursors are potentially personal
metadata, not anonymization or proof of approval; keep outputs private.

The default batch inspects 100 entries; valid sizes are 1–1,000. Keyset order is by
cache key, with at most one extra bounded metadata row for lookahead. Recent rows
consume scan slots too. `has_more` does not establish that more eligible old rows
exist, and zero deletions can still require another batch. There is no automatic loop.

Continue with `--after-key CURSOR`, using the previous `next_cursor` from this same
command/database/cutoff. To apply a previewed batch, rerun its original cursor;
using that preview's `next_cursor` skips the previewed entries. Apply always selects
current metadata again, so a refresh after preview can prevent deletion.

Cursors are not bound deletion plans. Reusing an extraction cursor or one from a
different database/profile/cutoff can skip entries. New entries before the cursor
require a later pass without `--after-key`; an observed end is not a permanently
exhaustive cleanup guarantee.

## Transactions and stored state

Apply uses one existing writer lock and one transaction for selection, validation
and deletion. Only bounded keys/timestamps from the selected private table are
fetched. Malformed selected metadata, a busy writer, failed/partial deletion or a
commit error refuses/rolls back the entire batch with a safe diagnostic. Rows beyond
that batch are not validated. Preview needs no writer lock.

Source facts, revisions, change events, filters, running collection state,
extraction-cache entries, reviewed files, configured profile and all quota/usage
records stay intact. Pruning performs no inference, approval, retry or quota refund.
A later explicitly requested cached match sees a miss and passes through its normal
consent, input, evidence and budget gates. Deletion never approves a proposal or
measures model quality.

The database must already exist. Schema 7 uses the existing private table. Supported
schemas 3/4/5/6 without that table return an empty batch and retain their versions,
including apply mode. Inconsistent/unsupported schemas fail closed. There is no
schema migration, collection recovery, new dependency or change to inference
identity. Cleanup itself requires no model or profile-sharing permission.

## Backup and deletion limits

The [normal backup workflow](OPERATIONS.md) can preserve a copy before intentional
deletion. Post-prune backups/restores retain the new cache and unchanged source/
budget state; restoring an older backup can restore private proposals. Keep all
copies and exported responses private and ignored.

This is logical SQL deletion. Free pages, journals, filesystem history, previous
backups and exported review/proposal files may still contain old data. It does not
guarantee physical erasure, immediate space reclamation
or a size cap. No automatic expiry, scheduled cleanup, VACUUM, file deletion or
backup pruning is enabled. All validation uses disposable synthetic databases,
without real private-profile storage/transmission or a live model/source call.
