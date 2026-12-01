# Local profile and search editing (P2)

P2 adds native dashboard forms for the existing complete candidate profile:
preferences, education, experience, skills, languages, work authorizations and
projects. A draft is transient until preview, explicit review and confirmation.
No CV import, inference, collection, automatic application or external service is
introduced. The existing profile schema, date rules and analysis hash contracts
remain unchanged.

## Prepare a private workspace

The operator selects filesystem paths in the terminal. The browser never accepts
configuration/database paths. Clone the current validated configuration into a
new ignored directory ending in `.local`:

```text
uv run --locked --offline python -m career_intelligence.ui --config conf/settings.yml --init-workspace data/workspaces/personal.local
uv run --locked --offline --extra dashboard python -m career_intelligence.ui --config data/workspaces/personal.local/settings.local.yml --edit-profile
```

Open `http://127.0.0.1:8501`, then select **Profil et recherche**. Add `--port 8508`
when another local server already occupies the default port. Stop with Ctrl+C.
Initialization works without the dashboard extra; only browser rendering requires
the previously approved extra. A normal launch without `--edit-profile` keeps
editing disabled, overriding any inherited edit environment flag.

Initialization copies the selected profile into `profile.local.yml` and creates
`settings.local.yml` in a new private directory. Watchlist and source database
paths remain references to the original configuration: the database is not copied,
created, collected or reset. Existing destinations are refused. Two prepared files
are published together by staging and renaming a new directory within its resolved
parent. Source files are never replaced. If the source uses the repository example,
the copied facts are still synthetic and must be replaced/reviewed before personal
use. No graduation or availability date is inferred from the product timetable.

Editing is restricted to a non-symlink `profile.local.yml`/`profile.local.yaml`
alongside the selected settings file. Repository examples and other layouts remain
protected; create a private workspace rather than editing them through the app.
Private directories, profile locks and owned staging files are ignored by Git.

## Edit, review, confirm

1. Change fields or add/remove entries. These edits are a browser-session draft.
   Nullable facts remain unknown until explicitly entered; empty known lists and
   unknown lists are separate choices. Multiline evidence remains one reference
   per entry, not an implicitly split or independently verified citation.
2. Select **Prévisualiser les modifications**. The full candidate model is validated,
   including date precision, attested completion/ongoing states and compensation
   thresholds. Invalid input preserves the active profile and database; errors name
   only safe affected sections. No original private values appear in diagnostics.
3. Compare current and proposed values, then check the review box and select
   **Confirmer l'enregistrement**. Changing the draft invalidates its preview and
   confirmation. No-op previews do not rewrite the profile.
4. Reopen/restart to read the saved file. Saved facts are user declarations, not
   authenticated verification of education, work rights or skills. A projected
   graduation date does not imply completion; an absent employment end does not
   imply ongoing work. Existing domain validators remain authoritative.

Forms preserve array order and null/empty distinctions. Removing/readding entries
changes the full profile binding and requires any scoped analyses to be reviewed
again. The editor supports at most 20 entries per list, 10,000 characters per
string, 400 structural elements and depth eight. Larger existing profiles are not
truncated. The full serialized profile is capped at one MiB. Confirmed edits update
only the profile file; settings, source data, caches, reviews and quotas remain intact.

## Conflicts and atomic visibility

Snapshots parse each bounded file read with the same safe YAML/Pydantic rules as
CLI configuration. A snapshot binds resolved operator paths, settings/watchlist
bytes and the original profile bytes. Preview stores validated immutable candidate
bytes privately, with hashes for accidental tamper/conflict detection, not identity
authentication. A profile-specific OS lock serializes cooperating editor writers.

On confirmation, the service rechecks the full context and profile version, writes
and fsyncs a private temporary file in the same directory, rechecks, then performs
one atomic replacement. There is no multi-file profile/settings save. Failures
before replacement leave the active file intact. If acknowledgement cannot be
reread after replacement, the service reports unknown confirmation state and asks
for reload instead of assuming rollback or retrying. It does not promise power-loss
durability, cryptographic authenticity or protection against a hostile local
filesystem writer ignoring the lock. Cleanup is not a physical-erasure guarantee.

Other tabs/processes or manual edits to the profile/settings/watchlist cause a
conflict; the draft remains transient until explicit reload. Changing the operator
workspace clears editor widget state before displaying the next workspace. Two
local files/workspaces are not authenticated multi-user isolation: a shared server
still requires the ownership/authentication design in the product plan.

## Explicit deterministic refilter

Profile changes naturally invalidate existing revision/profile/filter and reviewed
analysis bindings. No cache/review is deleted, approved or automatically recomputed.
The opportunities page exposes missing/stale current filtering as before.

**Afficher mes offres filtrées** is a separate explicit action.
It uses the saved profile, not unsaved draft fields, and reuses deterministic
filtering in one transaction. Repeating the same action is idempotent. There is no
model, discovery request, score, eligibility review, refund or notification.
After success it opens the exploratory keep/review view at page one and clears additional
browsing restrictions. The offers page also exposes a separate refresh action
when results are stale. See [the usability guide](DASHBOARD-USABILITY.md) for
the current tabs, themes, result views and scope-count semantics.
The newer [search conversation](SEARCH-ASSISTANT.md) offers a minimal preference
entry point with autocomplete; the complete advanced editor remains available.

This operation takes the profile lock then the existing database writer lock;
it checks schema 7 and deliberately bypasses Store entry/migration/recovery.
Legacy schemas 3–6 remain readable in the dashboard and are refused by this write
path. Current source payloads are capped at 10,000 jobs/16 MiB for this UI action;
this bounds input work, not wall-clock latency. Failure rolls back filter changes
and leaves the saved profile active. Source/collection/cache/budget rows are preserved.

## Backup, tests and remaining milestones

The existing SQLite backup does not include profile/configuration files. Back up
the private workspace files separately, plus referenced database/watchlist files
as appropriate; the directory contains references, not a self-contained database.
Synthetic integration checks restore profile contents through the same validated
preview/save flow and preserve nulls, evidence and precision. Default tests never
read a real CV/private profile or reset a user database.

Offline service tests cover protected/disabled writes, no-op/confirmation, invalid
profiles, stale tabs/configuration, separate workspaces, locks, atomic replacement
failure, rollback, legacy refusal, source/budget preservation and tampered previews.
Pinned Streamlit AppTest covers actual fields, preview/confirmation invalidation,
restart, workspace switching and projected versus completed education. Installed
wheel smoke includes private profile initialization/save in every installation and
actual editor rendering with the dashboard extra. Windows/Linux CI retains all
three variants. P3 CV import and authenticated shared access remain unimplemented.

Local verification on 2026-12-01 (Windows, Python 3.12.14) passed 1,427 base tests,
1,513 with Ollama and 1,435 with the dashboard, including 30 new service/launcher/UI
cases across the variants. Ruff lint/format, offline source/wheel build and isolated
base/Ollama/dashboard wheel checks passed. The final UI label changes were checked
again with all eight dashboard/editor AppTests. Synthetic evaluation retained its
16 cases, zero model calls, zero replayed events and equal backup/restore state;
its annotations still await independent human review.

A browser trial saved a synthetic profile, restarted the local server, verified
the saved value and explicitly refiltered 630 jobs in a copy of the public pilot
database. The original example profile and public database hashes remained equal;
the observed browser resources were local. This does not validate real candidate
facts, model quality, personal release readiness or shared-user isolation.
