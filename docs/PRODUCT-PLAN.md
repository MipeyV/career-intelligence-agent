# Product plan: January 2027 personal pilot

## Reorientation and G1 approved, 2026-12-02

The requested [product/architecture review UX0](PRODUCT-REORIENTATION.md) is complete.
On 2026-12-02 the user approved its UX0–UX6 sequence, the
[frontend ADR](adr/0001-career-workspace-frontend.md) and read-only UX1 slice (G0).
The [exact dependency lot](UX1-DEPENDENCIES.md) was separately approved (G1).
The first [read-only UX1 workspace](CAREER-WORKSPACE.md) now implements the new
shell and opportunity journey; full product acceptance and write flows remain planned.
This document retains the earlier P0–P7 history and R1–R11 release checklist;
architecture acceptance does not activate inference or approve new dependencies.
P3 CV import is no longer automatic next work; its parser gate remains separate.

## Decision and delivery target

On 2026-11-30 the user approved reordering development around a complete personal
job-search product, with future use by other people. The target is regular
personal use from January 2027 to prepare for the end of the school year in June
2027. These are planning dates, not verified qualification completion or a declared
employment start date. Candidate availability and facts still require explicit
configuration and confirmation.

December is the implementation and trial period; January is the intended start
of regular use. This is a delivery objective, not a promise that unverified
features or model quality will meet a date. Release readiness depends on the
acceptance checks below. Keep a working product after each focused branch/PR.

This plan brings selected dashboard, profile and tracking work forward from the
old Phase 5, plus the minimum operational work needed for a personal pilot.
The original phase descriptions remain a record of technical capabilities and
backlog; they no longer prescribe the next delivery sequence. Advanced preparation,
LangGraph orchestration, external notifications and public hosting remain later
increments. No new dependency, paid service, cloud inference, CV transmission,
model download or actual live trial is authorized by this planning decision.

## Current baseline versus planned product

| Area | Implemented baseline | Remaining product work |
| --- | --- | --- |
| Discovery | Bounded Greenhouse collection, revisions, source outcomes and deterministic filtering through the CLI | Relevant verified boards, explicit refresh from the interface, freshness reporting and repeated real-use checks |
| Real sources | One-time Anthropic public pilot; watchlist sources remain disabled | Confirm relevant employers and validate/enable each supported source explicitly; unsupported coverage stays visible |
| Candidate | Validated YAML facts/preferences and conservative date/unknown handling | Editable local profile, confirmation flow and bounded CV import |
| Analyses | Reviewed eligibility/matching/compensation, opt-in unreviewed local proposals, budgets and caches | Useful presentation, current bindings and independently reviewed real-case quality |
| Web and tracking | Planned, with no browser dashboard or application-history service implemented | A complete browser journey and durable personal application state |
| Operations | Locked dependencies, Windows/Linux CI, backups and offline recovery tests | Product smoke/restart tests and a repeatable personal launch/restore procedure |
| Other users | Current application is a trusted single-user CLI with one configured database | Explicit ownership, authenticated access and tested isolation before a shared deployment |

The existing test count is evidence of covered contracts, not proof of useful
recommendations, real source coverage, browser usability or multi-user readiness.

## First personal release

The user can import a supported CV, correct and confirm a profile, configure a
search, refresh verified official sources, inspect opportunities with explanations,
save favorites and track applications/interview dates. The application preserves
these choices across restart. Unknown requirements, missing pay and failed
analyses remain visible. Original application links support a manual next action.

The first interface should contain four focused areas:

- **Profile and search:** confirmed facts, preferences, availability, CV import
  preview and explicit saves; distinguish unsaved changes from the active profile.
- **Opportunities:** bounded search/filter/pagination, current source status,
  freshness, explanations and a job detail page with attributable evidence.
- **Applications:** favorites, manual statuses, notes and explicitly entered
  interview/follow-up dates, with persistent history.
- **Overview:** new postings since a clearly defined visit/checkpoint, active
  applications and upcoming recorded dates. Counts use the full defined query
  scope, not the current page; show sample/coverage limitations explicitly.

“New to the source” and “not yet viewed by this user” are different states. An
overview counter never silently becomes a ranking or a hiring probability.
No application or recruiter message is sent automatically.

## Independently testable delivery sequence

### P0 — Product scope and architecture alignment

This documentation increment records the approved sequence, acceptance gates,
ownership boundaries and outstanding inputs. It changes no runtime behavior,
dependency, database schema or enabled source. Documentation checks and the
existing CI must pass before its PR is considered ready.

### P1 — Read-only local opportunities dashboard

Implemented on `feat/local-opportunities-dashboard`; see the
[guide](DASHBOARD.md). The optional Streamlit 1.67.0 set was separately approved
on 2026-11-30. This provides a browser view, not the complete personal release.

Deliver one vertical slice: a browser application over an ordinary application
query service, reading a configured workspace's stored current opportunities.
Include list/search/filter/pagination, a detail view, deterministic explanations,
source freshness/status and a clear empty/error state. Demonstrate both fixtures
and explicitly selected existing public pilot data without recollection/inference.

P1 uses Streamlit after the approved pinned dependency/lock review. Keep it optional so the base CLI and
Ollama-only installations stay independent. No new API service is required for
this slice. Bind the local server to loopback; the configured workspace is selected
by the local operator, never from an arbitrary browser-supplied filesystem path.

Exit checks: bounded stable queries and correct full-scope counts; no source,
cache, budget or configuration writes on page load, filtering or refresh of the
browser; no SDK import/inference/collection triggered by rendering; descriptions
and URLs rendered through validated safe presentation paths. Stale filter/analysis
bindings are visible and never presented as current. Service tests, a synthetic
app smoke test and restart/read-only checks pass. The interface displays only
implemented facts and distinguishes source availability from candidate decisions.

### P2 — Local profile and search editing

Implemented on `feat/local-profile-editor`; see [the editor guide](PROFILE-EDITOR.md).
The operator explicitly enables private file edits; all candidate facts/preferences
use the existing model, preview/confirmation and conflict detection. No CV is imported.

Add a workspace-bound application service for validated edits and an explicit
preview/save flow. Preserve existing config/hash/date/unknown contracts and avoid
partial multi-file saves. Profile changes make prior bound analyses stale; refresh
deterministic decisions explicitly, without model calls or recollection.

Exit checks: invalid input leaves active state intact; confirmed changes survive
restart; unknown dates and null/empty collections remain distinct; relevant hashes
and stale indicators update correctly. Tests prove that the configured second
synthetic workspace is unchanged by editing the first. Configure personal facts
only in ignored runtime data; keep repository examples synthetic.

The intervening [P2 usability increment](DASHBOARD-USABILITY.md) improves the
existing browser journey before importing CVs: compact icon tabs, native themes
and explicit profile application with separate known/uncertain result views.
It adds no source collection or inference capability and does not change P3's gates.
On 2026-12-01 the user further selected a conversation-first preference entry with
optional questions and requested less restrictive exploration plus filter tests.
The [implemented lexical conversation](SEARCH-ASSISTANT.md) supplies that bounded
journey without model calls; semantic interpretation remains unvalidated/later work.

### P3 — CV import with confirmation

Initially support bounded text-based PDF input and manual entry. Review and pin
any parser dependency before adding it. Treat uploads and extracted text as
untrusted private data; validate supported format, size, parser execution limits
and safe storage. Scanned/unsupported/encrypted or malformed files produce an
explicit explanation and a manual-entry path. OCR and additional formats are
separate decisions.

Show extracted text/proposed structured facts for correction and explicit user
confirmation before changing the active profile. Keep source attribution and
unknown dates; never infer graduation, verified skills or work rights. A model
assisted parser would require its own quality and consent gates. Upload alone
never grants permission to send a CV/profile to a local or remote model.

Exit checks: a synthetic PDF completes the import/preview/correct/confirm journey;
unsupported and failed imports leave confirmed facts intact; private files/text
stay outside Git, logs and other workspaces; replacement/deletion behavior is
documented. No unsafe filename/path becomes an operator-selected database/config.

### P4 — Favorites and manual application tracking

Persist favorites, manual application stages, notes and dated appointments in
workspace-owned records with history. Keep status transitions separate from source
lifecycle, filtering, eligibility, matching, notifications and verified profile
facts. Define transitions, repeated-command behavior and storage migrations in
this milestone, preserving legacy data and budgets.

Exit checks: favorites and transitions survive restart; repeated saves do not
duplicate history accidentally; a rejected/archived application does not close
the source job; explicit appointment dates retain their intended timezone/date
precision. Backup/restore preserves all new records and legacy charges/state.

### P5 — Relevant sources and an explicit refresh workflow

Confirm target roles/locations/employers early, while P1–P4 are developed. Reuse
official supported connectors and verify board identity/access/scope before
enabling each source. A small relevant selection is the initial pilot scope;
neither the 39-company watchlist nor all recruitment sites are declared covered.
New ATS connectors require their own milestone and official contract tests.

Add an explicit bounded collection action with run state, error/freshness display
and single-writer protection. Browser reruns/repeated submits must not silently
start duplicate collection. Failed/partial/limited snapshots never close jobs.
Apply the current profile through deterministic services and show uncertain
opportunities. Live source checks stay explicit and outside default CI.

Exit checks: operator-approved relevant sources work in a documented real trial;
fixture tests cover success/failure/partial/replay and UI-trigger deduplication;
an unsuccessful refresh preserves opportunities and personal tracking. Record
coverage and actual last successful collection. Scheduled refresh is a separate
optional operational increment with an explicit host/uptime policy.

### P6 — Evidence-based analysis in the product

Expose existing reviewed assessments and clearly labeled unreviewed proposals.
Measure extraction/matching on selected real cases with independent user
annotations, preserving failed trials and unknowns. Agree acceptance thresholds
after measuring the baseline and before tuning/evaluating held-out cases.

Exit checks: stale/unsupported/low-coverage results remain visible without an
invented score; dimensions explain their source/profile evidence; model failure,
absence or exhausted budget leaves the complete discovery/tracking journey usable.
Input sharing, providers and quotas remain explicitly configured. Measured model
quality is required before describing automatic recommendations as validated;
it is not a prerequisite for using the deterministic personal release.

### P7 — Stabilization and personal release

Reserve the end of December for real use, defect correction and the release
checklist, rather than assuming new features can continue until January. Adjust
scope explicitly if the target and observed progress diverge.

Reproduce the full synthetic journey below, then a separately authorized personal
trial on the user's machine. Document supported input formats, actual source
coverage, launch/update/backup/restore, Windows launcher alternatives and known
limitations. Extend Windows/Linux CI with the selected optional UI installation
and app smoke tests while retaining base/Ollama checks and offline inference-free
tests. Release automation follows a defined artifact/installation target.

## Personal release acceptance checklist (planned, none marked complete)

| ID | Observable success condition | Required evidence |
| --- | --- | --- |
| R1 | Start the browser application using documented commands on the user's Windows machine | Clean-install/launch smoke; no private data in error output |
| R2 | Import a supported synthetic PDF, correct a proposed fact, confirm and reopen the saved profile | End-to-end import/save/restart test; failed import preserves active state |
| R3 | Save search preferences and see current deterministic explanations change | Validation/hash/stale-binding regression checks |
| R4 | Refresh a declared relevant set of official sources and browse real opportunities | Explicit opt-in real-source record with coverage and freshness; offline error/replay tests |
| R5 | Distinguish source unavailable, uncertain requirement, missing pay and failed analysis | Browser states plus deterministic regression cases; no unsupported rejection |
| R6 | Favorite a job and record an application/interview, then restart | Persistent history and repeated-save checks; no automatic outbound action |
| R7 | Read overview counts and upcoming recorded dates with clear scope | Pagination-independent aggregation, checkpoint and timezone/date tests |
| R8 | Complete R3–R7 with the model unavailable | Offline failure-path journey; no hidden provider fallback |
| R9 | Restore a backup into a disposable workspace and recover the same personal/source/budget records | Transactional migration and backup/restore integration checks |
| R10 | Edit one of two synthetic workspaces without changing or displaying the other's private data | Workspace isolation tests; this is not authenticated shared-server isolation |
| R11 | Use the tool repeatedly and document defects, limitations and resolved blockers | Personal trial record and user review, distinct from synthetic test success |

## Later users and architecture boundaries

The first release is one trusted local operator with an explicitly configured
workspace. Process-global profile state, cross-workspace private caches and
browser-chosen paths are forbidden. UI session state is not durable storage or
an authorization boundary. Future requests must resolve an authorized owner
context server-side; caller-provided identifiers alone cannot grant access.

Before a shared pilot, design and implement authenticated ownership checks for
every profile, CV, preference, application, private analysis, export and backup
operation. Test two users and separate sessions, guessed IDs, stale sessions and
cross-user reads/writes. Decide which source-only records may be shared; keep
candidate-specific decisions/caches/budgets separately scoped. Legacy global
filter/cache/budget tables must not be assumed safe merely by adding a user ID.
Review database migrations/concurrency, upload handling, account recovery,
export/deletion/retention, access controls and server operations before deployment.

Keep the modular Python monolith and explicit application services. UI adapters
call services directly, without invoking/parsing CLI subprocesses or importing
optional SDKs. CLI remains supported. SQLite remains the local store; a shared
database/hosting choice follows the actual shared-pilot design. No microservices,
queue, autonomous-agent layer or infrastructure is introduced by this plan.

## Inputs and decisions still open

- Actual target roles, contract types, locations, languages, compensation policy,
  employers and employment availability; June 2027 school completion is not enough
  to infer any of these facts.
- Supported launch environment/availability for collection, preferred refresh
  rhythm and whether later users need independent installations or a shared host.
- Exact optional UI/PDF dependencies, versions, licenses, locked installation,
  privacy behavior and offline verification before their implementation increments.
- Independently reviewed real-case annotations and model-quality targets.
- Shared-pilot authentication, ownership/storage model, deployment and operational
  costs; review these before opening access or introducing services.

P1 implements the read-only local opportunities dashboard; P2 adds validated local
profile/search editing. Before reorientation, the next implementation was **P3**,
bounded CV import with correction/confirmation. The immediate action is now the
architecture/sequencing decision above. P3–P7 and the
complete personal-release checks R1–R11 remain pending; a successful browser smoke
does not establish personal trial completion or shared-user readiness.
