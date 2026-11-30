# Explicit bounded extraction-cache retention (2.5d)

`cache prune` previews one bounded batch of derived extraction responses. Adding
`--apply` explicitly deletes eligible entries in that current batch. No scheduled
cleanup, automatic expiry or inferred retention age is enabled. Source history,
reviews, candidate configuration and the inference ledger are never pruned by this
command. Use an ignored disposable database for experimentation.

## Preview, then apply

After the [disposable cache example](EXTRACTION-CACHE.md), select an explicit exact
timestamp with timezone. This cutoff is illustrative, not a recommended policy:

```text
uv run --locked --offline career-intelligence cache prune --config conf/cache-demo.local.yml --before 2026-01-01T00:00:00Z --batch-size 100
```

The default mode is `dry_run`: no database write, migration, writer lock, model
attempt or provider preflight. The database must already exist. An empty result
does not create it or start an inference window. Invalid timestamp/cursor/batch
arguments fail with a safe configuration diagnostic, without echoing input values.

To delete eligible entries in a fresh selection using those same arguments:

```text
uv run --locked --offline career-intelligence cache prune --config conf/cache-demo.local.yml --before 2026-01-01T00:00:00Z --batch-size 100 --apply
```

`--before` accepts an exact ISO timestamp with seconds, optional 1–6 fractional
digits and `Z` or a numeric timezone offset. It is normalized to UTC. Date-only or
timezone-free values and the unknown offset `-00:00` are refused. Eligibility is
strictly `stored_at < before`;
equal timestamps are retained. `stored_at` is the last successful save/explicit
refresh, not the posting date, last cache access or model response timestamp. Hits
do not refresh that date. The operator chooses the cutoff, including whether a
future cutoff is appropriate; the command does not silently infer a current age.

## Batches and cursors

Version-1 reports contain `mode`, `before`, `batch_size`, `after_key`, `scanned`,
`eligible`, `deleted`, `has_more` and nullable `next_cursor`. They contain no raw
response, source/profile text or per-entry listing. Cursor values are cache-key
hashes, not evidence of correctness or an authorization token.

- `batch_size` is a strict integer from 1 to 1,000; default 100. It limits entries
  inspected, not only entries deleted. Recent entries still consume a scan slot.
- The query walks the existing primary-key index in cache-key order, reading at
  most the batch size plus one bounded metadata row for lookahead. It does not
  load response/identity payloads, count the whole table or sort by age.
- `scanned` and `eligible` describe this batch only. `deleted` is zero for preview.
- `has_more` says more keys existed after this batch in that transaction, not that
  more old entries are known. `next_cursor` is the last scanned key when more exist.
- Repeat with `--after-key CURSOR` and the same cutoff/batch size to inspect the
  next batch. Use the returned cursor even when no entry was eligible/deleted.

To apply a previewed batch, rerun its **original** `--after-key` (or omit it for the
first batch). Passing the preview's `next_cursor` skips that batch. An apply command
always rereads current entries; a successful refresh since preview can make an
entry ineligible, and a newly inserted old entry can enter the batch. A preview is
not a frozen deletion plan or promise of the next result.

There is no automatic loop. Concurrent additions at keys before a cursor require
a later pass starting without `--after-key`. `has_more: false` only describes the
observed end of that pass, not a permanently exhaustive cleanup. A cursor from
another database/policy can skip entries; it does not bind or approve a plan.

## Transactions, failures and compatibility

Apply mode uses the existing writer lock and one transaction for selection,
validation and deletion. All selected key/timestamp metadata is validated before
any delete: keys must be 64 lowercase hexadecimal characters; stored timestamps
must match the writer's canonical UTC representation. A malformed selected row,
busy database, deletion mismatch or SQL/commit failure refuses/rolls back the whole
batch with a safe storage diagnostic. Rows beyond the current batch are not
validated. No source or collection-run recovery is performed.

Schemas 4/5/6/7 use the existing cache table without upgrades. Schema 3 without that
table is an empty cache and remains version 3 even with `--apply`. Inconsistent,
unrecognized or unsupported schemas are refused. This command adds no table, column, index or dependency. Schema 7 adds a separate
private matching-proposal cache; this extraction-only command never deletes it. Normal collection/cache writers retain their own migration
rules; this retention path never migrates implicitly.

Pruning never invokes a model or refunds reserved calls/output ceilings, including
unfinished, failed and cancelled work. Provider observations and window policies
remain intact. A later explicitly requested cached extraction sees a miss and
follows its normal validation, consent and reservation gates; removal is not an
automatic retry, refresh or model-quality verdict.

## Backup and limits

The [normal backup/restore workflow](OPERATIONS.md) can retain a copy before
intentional deletion. Restoring an older backup can restore old cache entries as
well; post-prune backups preserve the new cache and unchanged ledger. Keep all
copies private and ignored. This command does not prune backups, raw source
evidence, budget history or model proposals, nor enforce a total database-size cap.
Use the separately selected [private-proposal retention command](MATCHING-RETENTION.md)
to preview/delete a bounded batch of cached matching responses. Its cursors belong
to that table; do not reuse them for this extraction-only command.

SQL deletion is logical removal, not secure erasure or a physical disk-space
guarantee. Old bytes can remain in SQLite free pages, journals, filesystem history
or earlier backups. No VACUUM, secure-delete policy, file deletion or filesystem
cleanup is performed. Those operations require separate operational design.

Tests and installed-wheel checks use synthetic public data and temporary
file-backed SQLite. No real user database is pruned during validation, and no live
source/model request or private-profile transmission is needed.
