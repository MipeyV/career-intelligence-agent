# Implementation roadmap

## Current increment: UX2a search Copilot

On 2026-12-01 the user requested a product/architecture review before further
implementation, using the supplied HTML reference. [UX0](docs/PRODUCT-REORIENTATION.md)
contains the capability inventory, journeys, UX0–UX6 sequence and first
milestone criteria; [ADR 0001](docs/adr/0001-career-workspace-frontend.md) compares
the frontend options. On 2026-12-02 the user approved that architecture, sequence
and the first read-only UX1 slice (G0). The [G1 dependency lot](docs/UX1-DEPENDENCIES.md)
was approved on 2026-12-02. The first [read-only workspace](docs/CAREER-WORKSPACE.md)
now implements navigation/themes and opportunity browsing. On 2026-12-02 the user
approved [UX2a](docs/SEARCH-COPILOT.md), now adding lexical conversation, corrected
criteria, immutable preview/confirmation and separate refilter through existing
P2 services. Edition requires `--edit-profile`; dialogue stays transient. Durable
onboarding/history, broader profile editing, CV import and personal-product
acceptance remain pending. The earlier P0–P7 record and R1–R11
obligations remain intact; P3 CV import follows its separate parser gate and the
approved UX sequence. No new storage or inference is introduced by UX1.

Phase 1 scope and dependencies were approved on 2026-11-25. Milestones 1.1-1.6, 2.1, 2.2a–c, 2.3a–d and 2.4a–c were merged through PRs #1-#20 (including package-layout maintenance), with passing Windows/Ubuntu CI. The optional Ollama dependency set was approved on 2026-11-27. Increment 2.4b adds explicit compatible-total goal comparison, without dependencies, migrations or model calls.

## Active delivery priority: personal product, then other users

On 2026-11-30 the user approved a complete personal browser journey for regular
job searching from January 2027, preparing for the end of the school year in June
2027, with future use by other people. This reorders selected former Phase 5
dashboard/profile/tracking work ahead of advanced Phase 3 orchestration and Phase
4 external delivery. Those phase descriptions remain capability backlogs; their
numbers no longer define the next product sequence. This does not claim that
the later technical/model-quality or shared-hosting gates have passed.

The authoritative delivery sequence and planned R1–R11 acceptance checks are in
[the product plan](docs/PRODUCT-PLAN.md):

| Milestone | User-visible outcome | Status |
| --- | --- | --- |
| P0 | Product scope, boundaries, release criteria and updated development order | Merged in PR #34 |
| P1 | Read-only local opportunities dashboard over existing services/data | Implemented on `feat/local-opportunities-dashboard`; approved optional Streamlit extra |
| P2 | Explicit validated profile/search edits, durable saves and stale-analysis visibility | Implemented on `feat/local-profile-editor`; opt-in private workspace |
| P3 | Bounded text-PDF CV import, correction and confirmation | Next implementation; parser dependency review required |
| P4 | Persistent favorites, application stages, notes and interview dates | Planned |
| P5 | Verified relevant sources and an explicit bounded refresh workflow | Planned; target-source selection starts early, live checks stay opt-in |
| P6 | Reviewed analysis presentation and measured real-case model quality | Planned; deterministic usage stays functional without inference |
| P7 | Full journey, repeated personal trial, restart/backup/restore and stabilization | Planned; January target remains subject to acceptance evidence |

December targets implementation and real-use feedback, with a stabilization period
before regular January usage. A shared pilot follows a separate authenticated
ownership/isolation and operations design. New significant dependencies/services,
private inference, live trials and deployment retain their explicit review/consent
requirements. School-year dates are not application constants or verified profile
facts. CV import, multi-user isolation and validated automatic matching quality
remain planned; P1's read-only browser view is described below.

### P1 implementation: local read-only opportunities

User-approved Streamlit 1.67.0 is a separate `dashboard` extra, retaining every
existing locked package version. Add bounded query/result contracts, a single
SQLite read-only snapshot for full-query counts/list/detail/source health, a
profile/filter-bound ordinary service and a guarded loopback-only browser adapter.
Literal Unicode search, stable pagination, nulls, missing/stale filter bindings,
conservative multi-source presence and explicit safe application links remain
separate from reviewed eligibility/matching, source refresh and personal tracking.
No migrations, source/ledger/cache/config writes, collection recovery, model call,
source activation or new live collection occurs through rendering or navigation.

Windows/Linux CI adds the dashboard variant and actual offline AppTest/installed
wheel smoke while retaining base/Ollama coverage. The Windows host blocks a native
Pandas DLL used by the initial dataframe attempt; the supported list/detail view
uses text/layout/radio widgets without importing Pandas. Manual browser trials
select a synthetic fixture and the existing 630-post public pilot; semantic/model
quality and personal/shared release acceptance remain pending. See
[the guide](docs/DASHBOARD.md) and [dependency review](docs/DASHBOARD-DEPENDENCIES.md).

P1 local verification on 2026-11-30 passed 1,365 base tests (five optional modules
skipped), 1,451 with Ollama (one UI module skipped) and 1,367 with dashboard (four
Ollama modules skipped), including 43 new cases. Ruff lint/format, locked installs,
offline source/wheel builds and isolated base/Ollama/dashboard wheel checks passed.
Browser checks at desktop/mobile widths retained full-scope counts and observed
only local resources. Public model-quality and personal-release gates remain pending.

### P1b: readable source descriptions and flexible lexical search

Requested by the user after P1, before P2. Restore supported source headings,
lists and explicit emphasis through bounded, exact text-bound derived blocks,
with safe escaped rendering and original/plain fallback. Reuse the unchanged
normalizer without altering source facts, revisions, hashes or analysis contracts.
Add word-mode search with free term order and ignored accents, preserving technical
suffixes and the legacy phrase mode/default application contract. This is not
semantic/typo/synonym search or automatic importance/requirement interpretation.
No dependency, migration, source activation, inference or external service is added.
See [the contract](docs/READABILITY-SEARCH.md); P2 remains the next product milestone.

P1b verification passed 1,402 base tests (five optional modules skipped), 1,488 with
Ollama (one UI module skipped) and 1,405 with dashboard (four Ollama modules skipped),
including 38 added cases. Ruff lint/format, source/wheel builds and all three
isolated wheel checks passed. Source normalization and dependency files were
verified unchanged, original database hashes preserved, and backup/restored
presentation/search results matched. The unchanged 16-case synthetic evaluator
made zero model calls or replay events. The first 20 public pilot descriptions
retained exact projected text with source formatting; browser inspection confirmed
headings/lists/bold and local-only resources. This is presentation/retrieval
verification, not semantic-model quality or complete real-source coverage.

P1 local verification on 2026-11-30 passed 1,365 base tests (five optional modules
skipped), 1,451 with Ollama (one UI module skipped) and 1,367 with dashboard (four
Ollama modules skipped), including 43 new cases. Ruff lint/format, locked installs,
offline source/wheel builds and isolated base/Ollama/dashboard wheel checks passed.
Browser checks at desktop/mobile widths retained full-scope counts and observed
only local resources. Public model-quality and personal-release gates remain pending.

P0 local verification on 2026-11-30 (Windows/Python 3.12.14): locked offline base
installation, Ruff lint/format and 1,324 tests passed, with four optional-provider
modules skipped. Offline source/wheel build and isolated base wheel validation
passed. Five documentation files passed UTF-8, Markdown-fence and 99 local
link/anchor checks, including all eight planned milestones and 11 acceptance rows.
No runtime, dependency, schema, CI workflow or enabled-source change occurred;
no model, live collection or private CV/profile operation was run. Hosted CI
checks both existing base/Ollama variants on Windows and Ubuntu on the PR.

### P2 implementation: private profile/search editing

P2 adds complete native candidate/profile forms, transient drafts, validated
current/proposed previews and explicit confirmed single-file saves. A CLI-only
initializer stages a new ignored `.local` config/profile directory without
overwriting examples or copying/creating the source database. Editing requires
the operator's `--edit-profile` flag and a supported sibling private profile file.
Full file-context/profile-byte snapshots and a separate OS lock reject stale
cooperating edits; failed atomic replacement preserves the active file. Form/date/
evidence/null rules and all existing profile/hash contracts remain authoritative.

An explicit saved-profile refilter action uses the existing deterministic service
and one transaction, without Store migration/recovery, model or source requests.
It refuses legacy schemas for writing and bounds current source inputs. Source,
cache, budget and collection records remain separate from new filter decisions.
Two private workspace files are tested independently; this is not authenticated
shared hosting. No dependency, model download, private inference or automatic
review is added. See [the editor guide](docs/PROFILE-EDITOR.md); P3 follows after P2.

P2 local verification on 2026-12-01 passed 1,427 base tests, 1,513 with Ollama and
1,435 with dashboard, plus Ruff lint/format, offline build and all three isolated
wheel checks. Thirty new cases cover services, launcher and actual form behavior.
A synthetic browser save survived server restart; an explicit refilter updated
630 jobs in a disposable copy of the public pilot. Original profile/database
hashes remained unchanged. The 16-case synthetic evaluator retained zero model
calls, idempotent replay and equal backup/restore state; human annotation review
and personal/shared release acceptance remain pending.

### P2 usability: explicit filtered results and lighter forms

P2 usability follow-up on `feat/dashboard-usability` replaces nested form
expanders with icon tabs and compact fields, exposes native light/dark themes,
and connects explicit profile application to actual filtered results. Default
explicit matches, uncertain offers, gaps and stale decisions have separate views;
pre-decision scope counts stay visible in one read-only snapshot. Eleven new
cases pass within 1,435 base / 1,521 Ollama / 1,446 dashboard tests; final UI
AppTests, Ruff, offline build, three isolated wheels and synthetic evaluation
also pass. A synthetic browser example retained 31 matches / 465 uncertain /
134 gaps among 630 copied public postings. See the
[behavior and limitations](docs/DASHBOARD-USABILITY.md). P3 remains next.

### P2 conversation and exploratory discovery

The 2026-12-01 follow-up on `feat/search-assistant-and-discovery` implements the
user-selected local conversation with optional questions, autocompleted editable
criteria and explicit confirmation. Owned monochrome SVGs replace emoji adornment.
Default exploratory results retain uncertain opportunities; bounded lexical title
hints guide ordering without becoming semantic matches or changing the evaluator.
Six public-source/synthetic-preference scenarios explain strict-zero results on
the single-employer pilot. Thirty-five new cases pass within 1,462 base / 1,548
Ollama / 1,481 dashboard tests, plus Ruff, builds, isolated wheels and synthetic
evaluation. See [the scope and measured limitations](docs/SEARCH-ASSISTANT.md).
Semantic conversation, private inference and broader source coverage remain gated;
P3 CV import is still the next planned product milestone.

## Branches, reviews and CI/CD

The user authorized a direct commit and push of this initial baseline to `main`. Every later increment must use a dedicated branch and a PR to `main`. Start milestone 1.1 on `feat/phase-1-1-bootstrap`; keep each PR focused on a reviewable milestone and report its actual validation results.

Introduce CI in milestone 1.1 rather than waiting for the end of Phase 1. It must validate locked installation, Ruff lint/format, Pytest on Windows and Linux, and package building. Later milestones extend the same pipeline with their regression tests. In Phase 4, introduce delivery automation for Docker/release artifacts and the selected deployment target; deployment credentials and hosting are not assumed.

## Package organization: maintenance increment

Implemented on `refactor/package-layout`, after 2.4b: replace the flat source folder with responsibility packages for collection, persistence, analyses (matching/compensation), providers, CLI, shared primitives and evaluation. Configuration models remain central. Move provider contracts/replay out of extraction and shared proof/date/validation/hash helpers out of peer domain services; add import-boundary and optional-SDK isolation checks. The public CLI entry point and arguments stay unchanged; internal Python imports use the [implemented paths](ARCHITECTURE.md#2-package-layout). No dependencies, database migrations, prompt versions or domain behavior change.

Local validation on 2026-11-29 (Windows/Python 3.12.14): 718 base tests passed, with two optional-provider modules skipped; 762 tests passed with the approved Ollama extra. Ruff lint/format, source/wheel builds and isolated wheel validation passed for both variants. A one-off comparison against `main` found all 65 existing domain/configuration JSON schemas identical; legacy hash regression tests passed. The unchanged 16-case synthetic evaluator completed with zero replay-created events and matching restored records; backup/restore integration tests passed. Annotations still require independent human review, and no live source/inference/private-profile transmission was performed. Hosted Windows/Ubuntu base/extra checks are verified on the PR.

## Phase 1: deterministic MVP

Deliver a useful single-user CLI that collects at least one verified Greenhouse board, persists normalized postings and history, detects changes safely, and explains deterministic filtering. Keep the application executable after each implementation milestone. Do not implement all milestones in one iteration.

Dependency order: **1.1 -> 1.2 -> 1.3 -> 1.4 -> 1.5 -> 1.6**. Each milestone is independently reviewable and has a reproducible exit check.

### 1.1: executable package and configuration contracts

Implementation status: package, configuration CLI/models, examples, watchlist, lock, tests and CI workflow delivered on the dedicated branch. Local Ruff checks, 74 offline tests, source/wheel build and fresh-environment wheel verification pass on Windows/Python 3.12.14. Hosted CI results must be checked on the PR before declaring the milestone's cross-platform gate complete.

Deliver:

- `pyproject.toml`, a reproducible development lock, Python 3.12 baseline, `src/` package, and standard-library CLI entry point.
- Approved dependencies only: Pydantic, PyYAML, HTTPX, SQLAlchemy; Pytest and Ruff for development.
- Validated settings, source, and profile models; synthetic profile example; extensible company watchlist preserving all requested names/groups, with unverified sources disabled.
- `.gitignore` protecting `.env`, local profiles, CVs, databases, payloads, caches, logs, build output, and environments; `.env.example` with placeholders.
- README installation/help instructions that actually work on the tested environment.
- GitHub Actions for locked installation, Ruff lint/format checks, Pytest on Windows and Linux, and package-build validation, running on PRs to `main` and pushes to `main`.

Exit check: clean install from the lock; `--help` and `config validate` work with no API key or network. Unknown YAML fields, duplicate source keys, invalid dates/limits, unsafe YAML, and missing required configuration fail with actionable errors. Importing the package has no collection or database side effects. No candidate details appear in source code or fixtures. The first code PR passes the CI lint/format, test, locked-installation and package-build jobs.

### 1.2: Greenhouse collection and normalization

Implementation validation includes offline HTTP mocks and fixture replay. A one-request smoke check of Datadog's public Greenhouse board returned 391 normalized postings with a complete count. The shipped watchlist still requires explicit enablement and source review before recurring use. See the access notes in [ARCHITECTURE.md](ARCHITECTURE.md).

Deliver:

- Connector/snapshot protocol and offline fixture adapter.
- Shared HTTP policy with injected clock/sleeper, bounded retries and limits, redacted structured logs, and source failure isolation.
- Greenhouse adapter and Pydantic posting schema with explicitly unknown unsupported fields.
- Fixtures for ordinary, empty, malformed, encoded HTML, missing optional fields, duplicate source IDs, and count-mismatch responses.
- A CLI collection preview that works before persistence exists.

Exit check: mocked transport verifies URL/query construction, mapping, timeouts, 429/Retry-After, selected 5xx retry, non-retryable errors, response limits, and complete/partial/failed classification. No fabricated salary, seniority, publication date, eligibility, or remote policy. One failed board does not suppress a successful board. A manually enabled, opt-in smoke check records a verified official board and the source-access review; offline tests remain the default.

### 1.3: durable storage and deterministic identity

Implemented on `feat/phase-1-3-storage`, based on the pending 1.2 Greenhouse branch. The CLI supports optional persistence and paginated JSON listing. Tests cover restart/replay, exact source IDs, conservative URL aliases, collision records, immutable revisions, source rollback/retry, foreign keys and competing processes. Milestone 1.2 must be merged before reviewing the 1.3-only diff against main.

Local verification on 2026-11-27 passed 107 tests on Windows with CPython 3.12.14, Ruff checks, source/wheel builds and fresh-environment wheel installation. Tests ran in a separate ignored `.venv-storage` environment because Windows blocked the existing virtual-environment launcher. Hosted Windows/Linux CI remains to be checked on the PR.

Deliver:

- SQLAlchemy tables and initial schema version, transactional ingestion, run/source outcomes, and a tested exclusive-writer mechanism.
- Source identity resolution, conservative canonical URL aliases, versioned content fingerprints, immutable revisions, and first/last-seen observations.
- `collect` persistence plus `jobs list` for inspection.

Exit check: two processes run sequentially against the same temporary file database and preserve state across restarts. Replaying the same snapshot creates no duplicate jobs or revisions. Equal titles/descriptions with distinct source identities stay separate. Preserve identifying URL parameters. A -> B -> A changes create three revisions. An injected transaction failure rolls back source changes; retry succeeds. Concurrent collection is refused clearly without corruption. Newer unknown schema versions are rejected.

### 1.4: safe lifecycle and change events

Implemented on `feat/phase-1-4-lifecycle`. Schema migration 2 adds durable events and per-source presence with conservative reconciliation. The CLI exposes paginated change history and run-level change counts. Validation covers reopening without a content change, source failures, rollback, replay, scope/policy changes, depleted boards, disabled sources, multiple aliases, and migration of existing data. Hosted CI results are checked on the milestone PR.

Local verification on 2026-11-27 passed 120 tests, Ruff checks, source/wheel builds and isolated wheel installation using Python 3.12.14 on Windows.

Deliver:

- Field-level changes and idempotent events for new, updated, missing, returned, removed-from-source, and reopened observations.
- Complete-snapshot reconciliation scoped to the same source and coverage, with configurable grace and anomaly safeguards.
- `changes list` and run summaries distinguishing new discoveries from published dates and observed removal from employer-confirmed closure.

Exit check: controlled snapshots and a fake clock cover unchanged, title/description/deadline/pay changes, single omission, two complete omissions over the grace period, reappearance, HTTP failure, partial responses, anomalous empty results, disabled sources, changed scope, and aliases across multiple sources. Failed/partial runs reset the omission streak and never advance removal. No job is removed while another alias confirms presence. Replay produces zero duplicate events, including status-only reappearance.

### 1.5: conservative filters and usable CLI

Implemented on `feat/phase-1-5-filtering`. Schema migration 3 stores versioned evidence-bearing decisions. Persistent collection evaluates stored jobs, and `jobs refilter` refreshes decisions after preference changes. CLI job/history listings support JSON and terminal tables, with decision selection and location ordering before pagination.

Local verification on 2026-11-27 passed 155 tests, Ruff checks, source/wheel builds and isolated wheel installation on Windows/Python 3.12.14. The milestone PR provides the hosted Windows/Linux CI results.

Deliver:

- Configurable role aliases, ordered location preferences, explicit incompatible-title seniority rules, and an opt-in comparable-pay policy.
- `keep` / `review` / `exclude` decisions with evidence and configuration versions, persisted separately from postings.
- Table and stable JSON output; collection/run identifiers and per-source summaries; consistent documented exit codes.
- Refilter stored jobs after profile/preferences change without modifying source revisions.

Proposed exit codes: `0` for success, `1` for runtime/total collection failure, `2` for invalid invocation/configuration, `3` for partial source success. JSON schema includes an output version; machine output must not be mixed with logs.

Exit check: relevant unlabelled-junior roles and undisclosed pay remain discoverable. Explicit senior titles can be excluded with evidence. Ambiguous role/location and unknown work authorization remain reviewable. Base salary below the target alone does not exclude. Missing FX data prevents fabricated conversion. CLI JSON round-trips and contains official source links when available. Changing filter configuration changes decisions, not job/revision counts.

### 1.6: end-to-end validation and operational handoff

Implemented on `feat/phase-1-6-evaluation`. A 16-case synthetic development dataset includes relevance labels, expected decisions and rationales. The coding assistant curated its annotations, with independent human review pending. The measured report compares discovery retention, strict keep and a keyword baseline, records timing and replay/failure outcomes, and verifies backup/restore equality. See [evaluation/README.md](evaluation/README.md) and [docs/OPERATIONS.md](docs/OPERATIONS.md).

The offline end-to-end test covers settings, mocked Greenhouse GETs, normalization, updates, removal/reopening, exact replay, filtering, CLI output and restoration. Database commands use SQLite backup, integrity checks and atomic publication to a new destination. Hosted CI runs these checks on Windows and Ubuntu.

Local verification on 2026-11-27 passed 164 tests, Ruff lint/format, source/wheel builds and isolated wheel installation on Windows/Python 3.12.14. The synthetic evaluator completed with zero replay-created events and equal restored job/event records. Hosted CI is checked on the milestone PR; independent annotation review remains pending.

Deliver:

- Offline end-to-end tests spanning config -> connector -> normalization -> storage -> reconciliation -> filters -> CLI.
- Extend the GitHub Actions pipeline established in 1.1 with complete offline end-to-end and regression coverage; retain Windows and Linux checks for the CLI/database path, with no production secrets or live network requirement for tests.
- A small versioned, manually annotated baseline dataset (propose at least 12 synthetic descriptions: relevant, irrelevant, and ambiguous) and a transparent keyword-baseline report.
- Operating instructions for database location, collection/replay, failures, reset of disposable data, and backup/restore. Preserve data by default.
- Measured fixture workload: run latency, peak item count, duplicate events, and failure outcomes, with hardware/context recorded rather than invented service targets.

Exit check: all MVP acceptance criteria below pass; README commands run from a clean environment; one optional authorized live-source smoke run is documented separately. No LLM, OpenAI credentials, automatic applications, external messages, or hosted deployment are needed.

## MVP acceptance criteria

| ID | Required behavior | Verification |
| --- | --- | --- |
| A1 | Install and run CLI on the supported Python baseline | Clean locked install and CLI smoke test |
| A2 | Validate YAML preferences without personal constants in logic | Positive/negative configuration fixtures and source review |
| A3 | Collect at least one verified official Greenhouse board | Opt-in live smoke record plus mocked contract tests |
| A4 | Preserve unsupported data as unknown and retain attributable source evidence | Normalization fixture assertions |
| A5 | Persist across process restarts and replay idempotently | File-backed SQLite integration test |
| A6 | Resolve deterministic identities without merging different vacancies by text | Source-ID, canonical-query, and collision tests |
| A7 | Detect material changes including repeated historical content | Revision/field-diff and A -> B -> A tests |
| A8 | Reconcile absence only from complete, matching, validated source snapshots | Failure, partial, empty-anomaly, scope-change, and grace-period tests |
| A9 | Record reopening and avoid duplicate change events | Lifecycle replay tests; duplicate-event rate exactly zero on fixtures |
| A10 | Preserve ambiguous, unlabelled-junior, and unknown-pay opportunities | Annotated filter cases, with reason/evidence assertions |
| A11 | Isolate source failures and bound network work | Mixed-source integration tests and fake-clock budget tests |
| A12 | Produce useful terminal and versioned JSON output | CLI tests including exit codes and separate log stream |
| A13 | Keep secrets, private profiles, CVs, and runtime data out of tracked files | Ignore-rule checks and manual diff review |
| A14 | Pass required checks offline in CI | Ruff and Pytest on the agreed environment matrix |
| A15 | Publish reproducible baseline measurements and a working backup restore | Dataset/report review and temporary-database restore check |

Notification deduplication is not claimed complete in Phase 1: the acceptance gate covers durable change-event idempotency. Delivery deduplication is tested when notification providers exist. Likewise, Phase 1 provides no semantic matching score or comprehensive eligibility classification.

## Assumptions and validation register

| Question / assumption | Validation or default | Required by |
| --- | --- | --- |
| Approve the proposed Phase 1 dependency set and scope? | Approved by the user on 2026-11-25; record new significant dependency/scope decisions separately | Resolved |
| Python 3.12 works on the user's environment and dependency lock | Verified using uv 0.12.12 and managed CPython 3.12.14, with passing Windows/Ubuntu CI on PRs #1-#5 after the packaging cache fix. Local tests use a project-local temporary directory on this Windows host | Resolved for the Phase 1 support matrix |
| Which watchlist companies expose a usable Greenhouse board? | Verify an official careers link and token; keep unsupported entries disabled | 1.2 |
| Are intended source access and later commercial reuse permitted? | Review official source conditions; public API existence alone is insufficient | Enablement / Phase 6 |
| Does the response represent the whole requested scope? | Check documented response, count consistency, duplicates and real payload; conservatively classify uncertainty | 1.2/1.4 |
| Are 2 complete omissions over 24 hours suitable? | Proposed configurable default; calibrate against fixture and live observation behavior | 1.4 |
| Can raw evidence be retained locally, and for how long? | Phase 1 keeps all evidence until operator archival. Runtime data and backups are ignored in Git. Per-record purge controls and a recurring-run retention policy remain Phase 4 work | Documented for Phase 1; revisit in Phase 4 |
| What exact graduation date, work rights, languages and apprenticeship rules apply? | Preserve supplied precision and unknown facts; ask only when a decision depends on them | Phase 2 |
| What fallback pay threshold and currency policy are desired? | Leave fallback disabled until configured; no assumed FX or benchmark access | Pay filtering / Phase 2 |
| Which optional model and inference environment are available? | Validate Ollama hardware/context limits or optional remote account; no remote transmission by default | Phase 2 |
| Where will periodic execution run? | Local manual runs in Phase 1; validate persistent host, disk, network, backup and scheduler before automation | Phase 4 |
| Which alert channels, digest times and timezone are desired? | Configure provider credentials privately; Europe/Paris is the initial scheduling proposal | Phase 4 |

These do not all block the initial package milestone. Keep unvalidated integrations disabled and unknown candidate facts explicit rather than guessing.

Planning validation: the four documentation files passed local-link, UTF-8 decoding, code-fence and whitespace checks using PowerShell. All six Phase 1 milestone headings and 15 acceptance criteria are present. Python-based checks could not start because the resolved `python.exe` was inaccessible; no application tests or live-board smoke tests have run.

Milestone 1.1 supersedes the initial Python limitation: the approved environment was installed with uv, and the local application checks above now pass. No live-board smoke test has run; that belongs to 1.2. No production credentials, private candidate files or runtime database are included.

## Phase 2: structured intelligence

Introduce LangChain provider adapters only after reviewing their dependencies. Separate milestones: (2.1) structured job extraction with mock responses and grounded evidence validation; (2.2) eligibility rules and interpretations; (2.3) nine dimension rubrics, deterministic aggregation, confidence and coverage; (2.4) compensation components/provenance and optional authorized benchmarks; (2.5) versioned analysis caching and token/cost budgets.

### 2.1a: offline extraction contract

Implemented on `feat/phase-2-1-structured-extraction`: Pydantic quoted facts and nullable collections, exact field/span validation, explicit-empty evidence, a provider protocol and bounded local response replay. `jobs extract` binds output to an immutable selected revision and emits a separate JSON result without changing SQLite. Invalid output is rejected as a whole. Input/output bytes, cooperative timeout and a single attempt are bounded; profile and raw source data are excluded from provider requests.

Tests cover hallucinated/wrong-field evidence, Unicode offsets, date precision, null/empty distinctions, duplicate JSON keys, strict types, invalid UTF-8, response/input limits, provider failures, cancellation, historical revisions and read-only CLI behavior. Fixture responses are synthetic contract examples, not measured model quality. See [docs/EXTRACTION.md](docs/EXTRACTION.md).

Local verification on 2026-11-27 passed 196 offline tests, Ruff lint/format, source/wheel builds and isolated wheel installation on Windows/Python 3.12.14. The existing 16-case benchmark passed with zero replay-created events and backup/restore equality. Documentation links and code fences were checked. Hosted Windows/Ubuntu CI is checked on the increment PR; no live inference was run.

### 2.1b: optional local provider integration

Implemented on `feat/phase-2-1-ollama`: the approved optional extra pins LangChain Core 1.8.5 and LangChain Ollama 1.2.0, while preserving existing locked package versions. Explicit local settings plus `--ollama` select the adapter. Bounded model preflight and chat routes use no retries, redirects, proxies, tools, tracing or inherited credentials. Native schema output retains strict evidence validation. Candidate profiles are excluded; missing extra/model, malformed output, remote metadata and transport failures leave deterministic discovery usable. The adapter records the configured model tag and closes clients on failure/cancellation.

The base installation and optional extra have separate Windows/Ubuntu CI matrix entries, including isolated wheel checks. Tests use the real pinned LangChain/Ollama implementation with mock transport and do not open network connections. See [the dependency review](docs/OLLAMA-DEPENDENCIES.md) and [local-provider guide](docs/EXTRACTION.md). Actual installed-model/hardware compatibility and semantic extraction quality remain pending a separate opt-in synthetic live check; model downloads and remote providers are not enabled.

Local verification on 2026-11-27 passed 244 tests with the extra, plus 219 base tests with one intentionally skipped optional integration module. Ruff lint/format, source/wheel builds and isolated base/extra wheel checks passed on Windows/Python 3.12.14. The original synthetic benchmark and documentation link/fence checks passed; all pre-existing locked versions were preserved. Hosted CI is checked on the increment PR. No live model inference was performed.

### 2.1c: bounded synthetic live validation and span hints

Implemented on `test/phase-2-1-live-smoke`. The opt-in script uses a fixed synthetic posting and disposable SQLite, emits only safe summary/HTTP timing diagnostics, and makes one provider attempt per invocation with a maximum 120-second client deadline. Default tests mock the provider and CI runs help without inference. Prompt v2 adds at most 64 configurable source-span hints by default, within the existing input-byte budget; evidence validation remains exact and never repairs output.

On 2026-11-28, qwen3:8b timed out at 90 seconds, and qwen2.5-coder:7b returned unsupported evidence under prompt v1. A subsequent qwen2.5-coder:7b run with prompt v2 passed the fixed case in 13.47 seconds, with one grounded fact, preserved unknowns and unchanged SQLite bytes. See [docs/LOCAL-SMOKE.md](docs/LOCAL-SMOKE.md). These observations establish compatibility for that short case, not general extraction quality or model ranking. No new dependency or downloaded model is introduced.

Local offline verification on 2026-11-28 passed 258 tests with the extra and 233 base tests, with the optional provider integration module intentionally skipped in the base variant. Ruff lint/format, package build, isolated wheel validation and the original synthetic benchmark passed. Hosted base/extra Windows/Ubuntu checks are verified on the increment PR. Default CI has no live inference.

Gate: annotated relevant/irrelevant/ambiguous cases; hallucinated evidence rejected; local provider works with no OpenAI key; remote provider remains optional; malformed/model-unavailable/budget-exhausted paths retain deterministic behavior. Matching is reproducible for fixed dimension inputs and never described as hiring probability. CV enrichment is opt-in and cannot silently turn inferred facts into verified skills.

### 2.2a: reviewed deterministic eligibility

Implemented on `feat/phase-2-2-eligibility`: read-only `jobs eligibility` evaluates explicitly reviewed source constraints against a bound profile snapshot and selected immutable job revision. A template defaults to unreviewed/partial and cannot be mistaken for an approved requirement set. Exact quotes, safe bounded YAML, review provenance and explicit assessment dates are validated. Output gives scoped statuses, per-rule evidence/reasons, versioned hashes and uncovered rule families.

Rules cover availability/deadline intervals, expected graduation windows, merged experience bounds with explicit apprenticeship treatment, literal degrees, configured language scales, declared work-authorization status and attested feasible locations. Missing facts, partial dates, uncertain experience credit, incomplete profiles and unmapped equivalences remain reviewable. Degree completion is not invented. Preferred gaps cannot cause hard ineligibility. There is no mutation of job state or candidate facts, no network/model call and no schema migration. See [docs/ELIGIBILITY.md](docs/ELIGIBILITY.md).

Local verification on 2026-11-28 passed 325 offline tests with the extra and 300 base tests, with the optional provider integration module intentionally skipped in the base variant. Ruff lint/format, source/wheel builds, isolated base/extra wheel validation, the original synthetic benchmark and documentation checks passed on Windows/Python 3.12.14. Hosted Windows/Ubuntu CI is checked on the increment PR. No live model or source call was run for this increment; synthetic eligibility annotations still require independent review.

### 2.2b: compound requirements and dated facts

Implemented on `feat/phase-2-2-compound-requirements`: version-2 review trees support bounded AND/OR logic with branch-level evidence and explanations. A failed alternative does not reject a passing or unresolved route. All branches are validated, IDs are globally unique, nesting is bounded, and only root requirements may be preferred. Existing flat v1 reviews remain accepted; assessment/evaluator versions are 2.

Education completion and ongoing/ended employment require explicit dated attestations and evidence references. Definite experience is not extrapolated beyond an ongoing attestation. Degree completion and time windows apply to the same education entry. Unknown new fields preserve frozen legacy profile/filter hashes, while known facts invalidate prior bindings. No source/profile/database mutation, model call, dependency addition or migration is introduced. See [docs/ELIGIBILITY-V2.md](docs/ELIGIBILITY-V2.md).

Local verification on 2026-11-28 passed 391 offline tests with the extra and 366 base tests, with the optional provider module intentionally skipped in the base variant. Ruff lint/format, source/wheel builds, isolated base/extra wheel checks, the original benchmark and documentation checks passed on Windows/Python 3.12.14. Tests cover all 32 two-child truth-table combinations, tree limits, unused-branch evidence, dated facts, same-degree binding, frozen legacy hashes and read-only CLI behavior. Hosted Windows/Ubuntu CI is checked on the increment PR; no live model or source was called.

### 2.2c: scoped degree-equivalence reviews

Implemented on `feat/phase-2-2-degree-equivalences`: review schema 3 adds explicit positive/negative decisions for an education-index/accepted-label pair within one degree rule. Each decision needs a rationale and bounded evidence references. Mappings are not shared between rules and do not imply completion, dates, hierarchy, recognized authority or transitive equivalence. Unknown alternatives remain unknown; negative decisions can establish a degree contradiction only with exhaustive education coverage and every relevant path resolved. Invalid references invalidate the full assessment, including unused alternatives.

New templates and assessment/evaluator output use version 3; flat schema-1 and compound schema-2 reviews remain accepted without mappings. Per-qualification results expose the matching basis and relevant mapping indices. Existing job/revision/profile binding protects against stale or reordered education, while decision provenance enters review/assessment hashes. Profile/filter hash logic remains unchanged. No dependency, migration, model call or evidence file/URL lookup is introduced. See [docs/DEGREE-EQUIVALENCES.md](docs/DEGREE-EQUIVALENCES.md).

Local verification on 2026-11-28 passed 435 offline tests with the extra and 410 base tests (one optional provider module intentionally skipped), Ruff lint/format, source/wheel builds and isolated base/extra wheel checks on Windows/Python 3.12.14. The existing 16-case synthetic benchmark and backup/restore integration tests passed. The 44 added cases cover proof requirements, incomplete and exhaustive negative reviews, accepted alternatives, same-entry completion/windows, unused-branch validation, scope isolation, legacy schemas, hash invalidation and read-only CLI behavior. Documentation links, code fences, UTF-8 and the example's exact quote span were checked. Hosted Windows/Ubuntu CI is checked on the increment PR; no live model or source was called. Annotations remain synthetic and independently unreviewed.

### Remaining 2.2 work (planned)

General cross-condition bindings beyond the bound degree rule, inferred or broader equivalence handling (including language labels) and automatic semantic normalization still need their own reviewed contracts and tests. Attestations do not establish independently verified world truth. The engine does not establish real-world eligibility accuracy or replace verification of legal/work rights. Independent annotation review and a held-out benchmark remain pending; scoring and compensation stay in 2.3/2.4.

### 2.3a: reviewed multidimensional matching contract

Implemented on `feat/phase-2-3-matching-contract`: a separate offline service and read-only `jobs match` command aggregate locally reviewed ratings across the nine planned dimensions. Explicit versioned policy defines all weights, five rubric anchors per dimension and confidence/coverage gates. Reviews require exact source quotes, known scalar/explicit-empty profile references and job/revision/profile/policy binding. Every supplied dimension is validated, including those excluded by weight/confidence. Unknowns and null/empty notes are preserved; the template is unreviewed and unusable until provenance is supplied.

Deterministic rational arithmetic calculates a weighted mean over included dimensions, reports coverage/confidence and withholds the overall score when coverage is insufficient. Reviewer confidence is uncalibrated and configured fit is not hiring probability. Policy contents, assessment evidence/notes and review provenance are hashed. Profile/source/filter/eligibility/application state remains unchanged. CI adds CLI help and isolated installed-wheel matching validation for Windows/Ubuntu and base/extra variants. No dependency, migration, model call or evidence-file lookup is introduced. See [docs/MATCHING.md](docs/MATCHING.md).

Local verification on 2026-11-28 passed 527 offline tests with the extra and 502 base tests (one optional provider module intentionally skipped), Ruff lint/format, source/wheel builds and isolated base/extra wheel execution on Windows/Python 3.12.14. The 92 added cases cover level/weight contracts, missing facts, confidence/coverage boundaries before rounding, extreme finite weights, stale bindings, evidence validation even for excluded dimensions, safe/redacted loaders, null/empty preservation, historical revisions and read-only CLI behavior. The original 16-case synthetic benchmark completed and backup/restore integration tests passed. Documentation UTF-8, local links, fences and the example quotation span were checked. Hosted Windows/Ubuntu CI is checked on the increment PR; no live model or source was called. Independent annotation review remains pending.

### 2.3b: offline matching proposals and review boundary

Implemented on `feat/phase-2-3-matching-proposals`: `jobs match --response-fixture` exercises a versioned nine-dimension response/prompt contract using one bounded local file replay. The in-memory request contains selected posting fields, bounded hints, validated profile and rubric definitions; no endpoint or profile-sharing option is exposed. Full request bytes/system/schema/options are hashed and budgeted before replay, with independent `matching_proposals` settings. Strict JSON and shared source/profile-presence validation discard a malformed or unsupported response as a whole. Cancellation propagates; timeout is cooperative and does not preempt blocking filesystem I/O.

Results bind the selected job/revision/profile/policy and prompt/input/response hashes. Their draft review has null reviewer metadata and no aggregate score; both envelope and draft are rejected as an approved matching review. Model-supplied review metadata, policy overrides and global scores are refused. Null/empty distinctions and unknown pay remain visible. Keep the envelope locally for provenance; later reviewed assessments do not embed it. Discovery and existing reviewed scoring survive replay failures. No dependency, migration, model call, profile transmission or evidence-file lookup is introduced. Installed-wheel validation exercises this fixture replay in both base/extra environments. See [docs/MATCHING-PROPOSALS.md](docs/MATCHING-PROPOSALS.md).

Local verification on 2026-11-28 passed 582 offline tests with the extra and 557 base tests (one optional provider module intentionally skipped), Ruff lint/format, source/wheel builds and isolated base/extra wheel execution on Windows/Python 3.12.14. The 55 added cases cover input/response bounds, profile/rubric/request hashing, malformed and self-approved responses, whole-response evidence rejection, null/empty preservation, cooperative timeout/cancellation, safe diagnostics, historical selection, mandatory local review and read-only CLI behavior. The original 16-case synthetic benchmark completed and backup/restore integration tests passed. Documentation UTF-8, local links, fences and public proposal quotation spans were checked. Hosted Windows/Ubuntu CI is checked on the increment PR. No live inference/source call or model-quality measurement was performed; independent annotation review remains pending.

### 2.3c: explicitly gated local matching integration

Implemented on `feat/phase-2-3-local-matching`: `jobs match --ollama` uses the existing approved adapter only after local model configuration, explicit `matching_local.share_profile: true` and a unique allowlist of scalar/null/explicit-empty profile paths. Default sharing remains false. Field resolution/input budgeting precedes every provider request. Only selected `profile_facts` are supplied; unshared references invalidate the entire output. Inputs are snapshotted across the await. Loopback-only routing, local-model preflight, native schema/no repair, no tracing/credentials/proxies/redirects/retries, HTTP size bounds and pinned client cleanup remain covered offline.

Proposal envelope version 2/prompt v2 add selected paths, model tag, provider attempts and a hash of model/sharing/budget configuration. Response schema and reviewed scoring remain version 1, and no output becomes an approved review automatically. Replay still transmits nothing; missing consent/extra, provider failures and invalid evidence leave deterministic discovery/scoring usable. Base/extra installed wheels exercise the disabled-sharing gate without contacting a daemon. No dependency or migration is added. See [docs/LOCAL-MATCHING.md](docs/LOCAL-MATCHING.md).

Local verification on 2026-11-28 passed 628 offline tests with the extra and 584 base tests (two optional provider modules intentionally skipped), Ruff lint/format, source/wheel builds and isolated base/extra wheel checks on Windows/Python 3.12.14. The 46 added cases cover explicit consent/selection, projection/unknowns, snapshot stability, unshared-reference rejection, provider-setting hashes, missing extra, real pinned SDK mock HTTP, preflight refusal, tracing/credential suppression, response limits, timeout, client cleanup and read-only CLI behavior. The original 16-case synthetic benchmark completed and backup/restore integration tests passed. Documentation UTF-8, links and fences were checked. Hosted Windows/Ubuntu CI is checked on the increment PR. No live matching/model/source call, model download or private-profile transmission occurred; hardware/context quality and independent annotation review remain pending.

### 2.3d: compare current reviewed opportunities

Implemented on `feat/phase-2-3-reviewed-ranking`: `jobs rank` accepts up to 64 explicitly selected bounded local review files and recomputes matching against one profile/policy and current revisions from a single read-only storage query. Malformed, stale, unavailable or unsupported inputs are isolated as indexed safe issues. All reviews for a duplicated job ID are refused. No favorable historical assessment is substituted, and proposals cannot act as approved reviews.

Scores are ranked only within identical included dimension sets; equal coverage/count alone is insufficient. Unknowns and insufficient coverage remain visible in `unranked`, without zero filling or hard rejection. Published six-decimal scores use competition ties and job-ID display order, with no global cross-group rank. Coverage gating still occurs before rounding. Versioned reports/hashes retain assessment evidence/provenance and distinguish complete/partial/failed outcomes. Source lifecycle, eligibility and application tracking stay separate. No model call, profile sharing, state mutation, dependency or migration is introduced. See [docs/RANKING.md](docs/RANKING.md).

Local verification on 2026-11-29 passed 657 offline tests with the extra and 613 base tests (two optional provider modules intentionally skipped), Ruff lint/format, source/wheel builds and isolated base/extra wheel checks on Windows/Python 3.12.14. The 29 added cases cover comparability, confidence/weight inclusion, published-score ties, stale/duplicate/unsupported inputs, partial outcomes, unknown retention, hash reproducibility, one-query latest selection, bounds and unchanged database/profile/policy bytes. The old `.venv-storage` environment encountered a Windows native-SQLAlchemy application-control error; fresh locked `.venv-ranking` / `.venv-ranking-base` installs passed without dependency/security-policy changes. The original synthetic benchmark completed and backup/restore integration tests passed. Documentation UTF-8, links and fences were checked. Hosted Windows/Ubuntu CI is checked on the increment PR. No live inference or source call occurred; annotation review and real-world quality validation remain pending.

### Remaining 2.3 work (planned)

Opt-in live matching model/hardware/context validation, independently reviewed automatic dimension analysis and held-out quality/stability measurement remain planned. Exact quotes and profile paths establish presence, not semantic correctness of proposed or manually reviewed ratings. The synthetic policy is not calibrated or personalized; fixture/mock transport success is not a live-model quality check. Compensation normalization/provenance remains 2.4, while persistent analysis caching and model budgets remain 2.5; these are not implied by a passing reviewed contract or ranking.

### 2.4a: reviewed compensation provenance and annual rates

Implemented on `feat/phase-2-4-compensation-provenance`: read-only `jobs compensation` evaluates source-bound local reviews with separate employer components, external benchmarks and estimates. Exact bounded decimal strings preserve ranges/zero/unknowns. Employer components, explicit empty absence and recurring payment counts require exact source quotes. External context requires attributable references or method/assumptions, without fetching or verifying those references. Dates retain supplied precision and all IDs/record counts are bounded.

Isolated Decimal arithmetic normalizes known monetary employer amounts only when the annual period or annual payment count is explicitly reviewed from source. No schedule, FX, tax basis, guarantee, share value or percentage denominator is inferred. Signing/one-time payments and unresolved equity stay outside annual normalization. No components/totals are summed, and context never replaces employer pay. Original/source/normalized data and versioned review/assessment hashes remain separate. No profile binding is needed for source-pay facts, and no source/profile/filter/matching/ranking state is changed. CI adds command help and installed-wheel checks in base/extra Windows/Ubuntu variants. See [docs/COMPENSATION.md](docs/COMPENSATION.md).

Local verification on 2026-11-29 passed 716 offline tests with the extra and 672 base tests (two optional provider modules intentionally skipped), Ruff lint/format, source/wheel builds and isolated base/extra wheel checks on Windows/Python 3.12.14. The 59 added cases cover source-backed payment counts, exact decimal arithmetic independent of ambient context, open/zero bounds, one-time/equity/percentage unknowns, separate provenance, bounds/IDs, unsupported and stale evidence, safe loading, historical selection and unchanged database/profile bytes. The original 16-case synthetic benchmark completed and backup/restore integration tests passed. Documentation UTF-8, links, fences and the runnable example's exact quote spans/calculation were verified. Hosted Windows/Ubuntu CI is checked on the increment PR. No model or external-source call occurred; independent annotation review and real-world compensation accuracy remain pending.

### 2.4b: compare explicit employer totals with configured goals

Implemented on `feat/phase-2-4-compensation-comparison`: `jobs compensation --review ... --compare-policy ...` recalculates the source assessment and compares each explicit employer total separately with current profile target/fallback goals. An explicitly selected versioned policy declares tax basis and total certainty; null/mismatched basis, currency or annualization remains not comparable. Known interval bounds yield meets/below/overlaps, insufficient open bounds remain uncertain, and missing thresholds stay unknown. Existing numeric profile goals are converted through their validated decimal-string representation; no extra precision is invented.

Base pay, benchmarks and estimates cannot replace a missing total. Multiple totals remain separate and require review, with no favorable choice, package aggregation or global decision. Comparisons bind current full profile/policy hashes and preserve the nested source-only assessment unchanged. No profile schema/hash migration, model, dependency, external source, automatic exclusion or matching/ranking update is introduced. Installed-wheel validation exercises the option in both base/extra variants. See [docs/COMPENSATION-COMPARISON.md](docs/COMPENSATION-COMPARISON.md).

Local verification on 2026-11-29 passed 755 offline tests with the extra and 711 base tests (two optional provider modules intentionally skipped), Ruff lint/format, source/wheel builds and isolated base/extra wheel checks on Windows/Python 3.12.14. The 39 added cases cover independent target/fallback outcomes, inclusive/open bounds, unknown/mismatched bases/currencies/counts, alternative totals, context/base exclusion, decimal precision, profile/policy binding, safe loading and unchanged database/profile/review bytes. The original synthetic benchmark completed and backup/restore integration tests passed. Documentation UTF-8, links, fences and the runnable comparison example's exact evidence/results were verified. Hosted Windows/Ubuntu CI is checked on the increment PR. No live model or source call occurred; semantic/numeric interpretation and annotation provenance still require human review.

### 2.4c: reviewed packages and explicit alternatives

Implemented on `feat/phase-2-4-reviewed-packages`: separately reviewed employer package memberships and explicit alternative groups, bound to the source revision and full compensation-review hash. Unknown selections/composition stay visible; every source/reference is validated and shared members are exposed without double counting. Individual exact-decimal checks require known identical currency, tax basis, certainty and reference date plus source-backed annual amounts; missing bounds/bases stay unknown/not comparable. Components are not summed, no alternative is selected, and no-conflict does not prove full consistency. Source assessment and goal-comparison outputs remain unchanged. The CLI offers mutually exclusive package-template/review options requiring a source-pay review. See [docs/COMPENSATION-PACKAGES.md](docs/COMPENSATION-PACKAGES.md).

Local verification on 2026-11-29 passed 827 offline tests with the extra and 783 base tests (two optional provider modules intentionally skipped), Ruff lint/format, source/wheel builds and isolated base/extra wheel checks on Windows/Python 3.12.14. The 65 new cases cover explicit/shared memberships, alternative groups, graph/reference bounds, null/empty distinctions, unsupported evidence, stale source/full-review binding, exact/open bounds, incompatible currencies/bases/dates, safe YAML/redaction and unchanged files. The unchanged 16-case synthetic benchmark completed with zero replay events and equal restored records; backup/restore integration tests passed. The documented example's exact quotes, links and outcomes were verified using synthetic reviewer metadata only. Hosted Windows/Ubuntu base/extra CI checks the increment PR. No live source/model call or private-profile transmission occurred; semantic/numeric interpretations and independent annotation review remain unvalidated.

### Remaining 2.4 work (planned)

Automatic interpretation, exhaustive numeric package reconciliation and optional authorized benchmark/dated FX integration remain planned. Numeric interpretation and external authority still need human verification; exact quotes prove textual presence rather than correctness. There is no inferred equity valuation, tax conversion, market recommendation or measured real-world compensation accuracy. No paid/external service is implicitly selected.

### 2.5a: opt-in source-only extraction cache

Implemented on `feat/phase-2-5-extraction-cache`: `jobs extract --cache` wraps the existing validator in a small application workflow and persists successful grounded responses in a separate SQLite table. Schema 4 adds a unique request key and job-revision foreign key; source reads and uncached extraction remain read-only on schema 3. Cache-only migrations/writes preserve collection state. Every hit is revalidated against exact source spans; corrupt/invalid records fail closed without provider fallback. Explicit refresh replaces a derived entry only after a new success. No lock spans inference: concurrent misses may both execute, with the first committed success retained by default.

Keys bind full request/result schemas, prompt version, source revision/fingerprint, all extraction limits, runtime/provider settings and bounded fixture bytes or a declared local model digest. Ollama cache selection requires an explicit digest declaration; it is not independently verified and hits perform no model preflight. Inputs are snapshotted across awaits. Cached mode emits a versioned envelope with current-invocation attempt counts; uncached output remains unchanged. Write failures retain successful extraction with a diagnostic. No profile analysis, reviewed decision, global budget, actual model usage/cost, pruning, dependency or service is introduced. See [docs/EXTRACTION-CACHE.md](docs/EXTRACTION-CACHE.md).

Local verification on 2026-11-29 passed 879 offline tests with the approved extra and 835 base tests (two optional provider modules intentionally skipped), Ruff lint/format, source/wheel builds and isolated base/extra wheel cache execution on Windows/Python 3.12.14. The 51 new cache cases cover context/model/fixture invalidation, snapshot stability, corruption and missing-schema refusal, concurrent first-success behavior, failed refresh retention, cancellation, legacy read-only access, migration rollback, source-state preservation, real A-B-A revisions, backup/restore and CLI diagnostics. One additional boundary case protects application-workflow imports. The unchanged 16-case synthetic evaluator completed with zero replay-created events and equal restored records; backup/restore integration tests passed. Documentation UTF-8, relative links and fences passed. Hosted Windows/Ubuntu base/extra CI checks the PR. No live inference/source call, model download or private-profile transmission occurred; model quality and independent annotation review remain pending.

### 2.5b: persistent shared inference reservations

Implemented on `feat/phase-2-5-inference-budgets`: optional validated `inference_budget` settings define a named database/window policy with call-slot and requested-output-ceiling caps. CLI Ollama extraction (cached or uncached) and matching share atomic reservations committed before provider execution. First committed use freezes the full policy; edits under the same ID block inference instead of resetting quota. All attempt outcomes remain charged, including failed/cancelled/unknown work. Cache hits, failed consent/input gates, fixture replay and deterministic services do not reserve. No writer lock spans a provider await.

Schema 5 adds window/reservation tables with constraints and immutable terminal states; source/cache reads retain schema-3/4 compatibility. Budget-only writers preserve collection state. `budget show` is read-only, backup/restore preserves charges, and a configured live command emits a budget/result envelope. Exhaustion/unavailability reports zero provider attempts and cannot trigger a fallback/retry. Completion-recording failure retains the result and committed charge with a diagnostic. Actual input/output tokens and cost remain null; the ceilings are not measured usage or a monetary limit. No dependency, cloud service, private-profile permission or automatic scheduling is introduced. See [docs/INFERENCE-BUDGETS.md](docs/INFERENCE-BUDGETS.md).

Local verification on 2026-11-30 passed 920 offline tests with the approved extra and 876 base tests (two optional provider modules intentionally skipped), Ruff lint/format, source/wheel builds and isolated base/extra wheel reservation/cache checks on Windows/Python 3.12.14. The 41 added cases cover strict policies, inclusive independent caps, extraction/matching sharing, preflight refusal, cache/consent/input bypass, failed/cancelled/unknown work, concurrent processes, immutable window policies, completion replay, corrupted ledgers, migration rollback, collection-state preservation, backup/restore and CLI diagnostics. The unchanged 16-case synthetic evaluator completed with zero replay events and equal restored records; backup/restore integration tests passed. Documentation UTF-8, links and fences passed. Hosted Windows/Ubuntu base/extra CI checks the PR. No live source/inference, model download, private-profile transmission, actual-usage measurement or paid/external service was introduced. Independent annotation/model-quality review remains pending.

### 2.5c: provider-reported token observations

Implemented on `feat/phase-2-5-provider-usage`: the bounded local Ollama transport
observes final raw prompt/response counters before SDK coercion, preserving partial,
missing, invalid and explicit-zero values. Typed response metadata stays separate
from generated facts and survives safe failures/cancellation, with a response hash
and provider provenance. Schema 6 adds nullable immutable observations to terminal
reservations without backfilling old charges. Version-2 budget envelopes distinguish
per-attempt counts, aggregate coverage, known subtotals and fully covered totals.
All reservations stay charged; reported overruns do not change policy. Cache hits
never replay old usage. Costs stay null without pricing. No new dependency, live
inference or private-profile permission is introduced. See [docs/PROVIDER-USAGE.md](docs/PROVIDER-USAGE.md).

Local verification on 2026-11-30 passed 985 offline tests with the approved extra
and 919 base tests (three optional provider modules intentionally skipped), Ruff
lint/format, source/wheel builds and isolated base/extra wheel usage/reservation
checks on Windows/Python 3.12.14. The 65 added cases cover strict raw counters,
partial/missing/invalid/zero values, SDK coercion, failure/cancellation/cleanup,
concurrent captures, immutable completion, coverage/subtotals, corrupted rows,
schema-5 read-only inspection, migration rollback, backup/restore and cache hits
without historical telemetry replay. The unchanged 16-case synthetic evaluator
completed with zero replay events and equal restored records; backup/restore
integration tests passed. Hosted Windows/Ubuntu base/extra CI checks the PR.
No live source/model call, model download, price lookup or private-profile
transmission occurred. Provider counters are not independently measured usage;
semantic model quality and independent annotation review remain unvalidated.

### 2.5d: explicit bounded extraction-cache retention

Implemented on `feat/phase-2-5-cache-retention`: `cache prune --before ...` previews
one bounded keyset batch; only `--apply` deletes entries strictly older than the
explicit timezone-aware cutoff. The batch size limits inspected entries, with at
most one extra metadata row for lookahead. Validated cursors expose continuation
without global counts, full payload reads, implicit expiry or an automatic loop.
Apply reselects current data and validates the entire batch under one writer lock
and transaction, rolling back on malformed metadata, failed/partial deletes or
commit failure. Source/collection/filter state, budget charges and provider
observations remain intact. Schemas 3/4/5/6 retain their versions without migration
or recovery. No schema, dependency, model call or new permission is introduced.
Logical deletion does not guarantee physical erasure or disk-space reclamation;
backups can retain prior cached data. See [docs/CACHE-RETENTION.md](docs/CACHE-RETENTION.md).

Local verification on 2026-11-30 passed 979 offline base tests (three optional
provider modules intentionally skipped) and 1,045 with the approved Ollama extra,
Ruff lint/format, source/wheel builds and isolated base/extra wheel extraction,
preview/deletion and reservation probes on Windows/Python 3.12.14. The 60 new cases
cover strict timezones/cursors/types, exclusive cutoffs, read-only previews,
1,000-entry batches, continuation after deletion, refreshed entries, bounded
metadata reads, corrupt metadata, writer contention, failed/partial deletion and
commit rollback, legacy versions, unchanged source/running-collection/budget rows,
backup/restore, redacted CLI errors and explicit recomputation after pruning.
The unchanged 16-case synthetic evaluator reported zero replay events and equal
restored records. Hosted Windows/Ubuntu base/extra CI checks the PR. All pruning
used disposable synthetic databases; no real database, source/model request,
model download or private-profile transmission was involved. Independent
annotation review and broader model quality remain unvalidated.

### 2.5e: opt-in private matching-proposal cache

Implemented on `feat/phase-2-5-matching-proposal-cache`: `jobs match --cache`
revalidates bound fixture or explicitly enabled local Ollama proposals through the
existing matching validator. Full profile/policy snapshots, schemas, prompt,
runtime, limits and fixture bytes or declared model digest/sharing settings enter
the identity. Current consent, field-resolution and input gates precede lookup;
every hit remains an unreviewed draft, with no score or approval. Local hits make
no preflight/generation, reservation or historical usage replay. Misses/explicit
refreshes retain normal budget gates; failed refresh keeps the old success.

Schema 7 adds a separate potentially private revision-bound response cache. Legacy
schema-3/4/5/6 reads remain read-only; successful saves migrate additively without
collection recovery or budget changes. No writer lock spans inference. Concurrent
misses may both execute, with first committed success retained unless refreshed.
Rejected/unavailable entries fail closed without automatic inference; write failure
retains a valid draft with a diagnostic. Existing extraction pruning leaves this
table intact; private-proposal retention/deletion remains planned. No dependency,
live inference, profile-sharing permission or reviewed-score mutation is added.
See [docs/MATCHING-CACHE.md](docs/MATCHING-CACHE.md).

Local verification on 2026-11-30 passed 1,034 offline base tests (three optional
provider modules intentionally skipped) and 1,102 with the approved Ollama extra,
Ruff lint/format, source/wheel builds and isolated base/extra wheel cache/proposal/
reservation probes on Windows/Python 3.12.14. The 57 added cases cover full input
invalidation, current consent/allowlist/input gates, declared digest, strict hit
revalidation/corruption, failed refresh, shared quotas and usage isolation,
concurrent first-success behavior, nested snapshots, legacy reads/migrations and
rollback, backup/restore, extraction-prune isolation, safe CLI diagnostics and the
real pinned SDK over mock HTTP without generation/preflight on hits. The unchanged
16-case synthetic evaluator reported zero replay events and equal restored
records; backup/restore integration tests passed. Hosted Windows/Ubuntu base/extra
CI checks the PR. No live source/model call, download or private-profile
transmission/storage occurred; only public synthetic profiles and disposable
databases were used. Independent annotation review and model quality remain
unvalidated.

### 2.5f: explicit bounded private-proposal retention

Implemented on `feat/phase-2-5-matching-cache-retention`: `cache prune-matching`
previews one bounded batch of potentially private proposal responses; only
`--apply` deletes entries strictly older than an explicit timezone-aware cutoff.
It shares the metadata-only transaction engine with extraction retention while
selecting a fixed separate table. Extraction behavior/report contracts stay
unchanged, and private reports identify `cache_kind: matching_proposals` without
reading private response/profile content. Scanning is bounded to 1,000 entries
plus one lookahead row, with explicit keyset continuation and no automatic loop.

All selected metadata is validated before deletion under one writer lock and
transaction. Fresh selection protects entries refreshed since preview; malformed
metadata, busy writers and failed/partial deletes or commit failures refuse/roll
back the whole batch. Source history, running collection state, extraction cache,
reviewed files and all quota/usage records stay intact. No schema/dependency,
migration, recovery, inference, refund, implicit expiry or physical-erasure
guarantee is added. Supported older schemas without the private table remain
empty/read-only. Backups may retain pre-prune proposals. See
[docs/MATCHING-RETENTION.md](docs/MATCHING-RETENTION.md).

Local verification on 2026-11-30 passed 1,069 offline base tests (three optional
provider modules intentionally skipped) and 1,137 with the approved Ollama extra,
Ruff lint/format, source/wheel builds and isolated base/extra wheel extraction,
matching-cache and private-retention probes on Windows/Python 3.12.14. The 35 new
cases cover read-only previews, table isolation with identical keys, preservation
of source/running-collection/budget state, strict cutoff/pagination, refreshed
entries, bounded metadata reads, corrupt values, writer contention, SQL/partial
delete and commit rollback, legacy empty caches, inconsistent schemas, backup/
restore, safe CLI output and explicitly requested cache recomputation. The
unchanged 16-case synthetic evaluator reported zero replay events and equal
restored records; backup/restore integration tests passed. Hosted Windows/Ubuntu
base/extra CI checks the PR. All pruning used disposable synthetic databases;
no real user database/profile, live inference/source call or model download was
involved. Independent annotation review and model quality remain unvalidated.

### Remaining 2.5 work (planned)

Pricing with attributable rates, automatic expiry/size limits and ledger retention remain planned. Provider-reported tokens are not independent measurements or tokenizer estimates; unavailable counters and costs stay unknown. Local cached success is not a model-quality measurement. Broader automatic analyses and independently reviewed quality evaluation remain pending.

## Real-source pilot 1: manual use and Unicode output

Implemented on `feat/real-source-pilot` after explicit user opt-in. Verified
Anthropic's Greenhouse token through official careers links and performed one
bounded public API collection into a fresh isolated database with the committed
synthetic profile: 630/630 normalized rows, complete source, no collection issues.
Exact stored-snapshot replay produced zero additional events, and backup/restore
matched. Three exploratory cases were selected for human review; two uncertain
opportunities remained reviewable and an explicit Staff title followed the
configured discovery exclusion. No eligibility or matching score was invented.

The first command persisted successfully but failed during CP1252 JSON printing.
The CLI now uses ASCII-safe escaping for model-based JSON, preserving decoded
Unicode values, source data, schemas and hashes. Four subprocess cases reproduce
the boundary with multilingual/symbol/emoji data and cached/uncached output;
isolated wheel validation includes the legacy-encoding path. A reconstructed API
envelope from stored raw records replayed offline after the fix, without another
collection request or a claim of retained original HTTP bytes.

Two source-only local `qwen2.5-coder:7b` trials returned `invalid_output`, each with
1,024 reported output tokens. Both charges remain; no output was repaired, cached
or approved, and no extra attempt or budget reset was made. Cost stays unknown.
The model's exact failure cause and broader quality remain unestablished. Local
review templates retain null reviewer/date fields. Runtime data stay ignored,
and all shipped watchlist sources remain disabled; a disabled Anthropic reference
records the verified one-time scope without enabling recurring access or reuse.
See [docs/REAL-SOURCE-PILOT.md](docs/REAL-SOURCE-PILOT.md).

Offline validation on 2026-11-30 passed 1,073 base tests (three optional provider
modules intentionally skipped) and 1,141 with the approved Ollama extra, Ruff
lint/format, source/wheel builds and isolated base/extra wheel probes including
forced CP1252 JSON output on Windows/Python 3.12.14. The four new process cases
cover preview/persistence and cached/uncached proposal output with lossless Unicode
round-trips and no duplicate events on replay. The unchanged 16-case synthetic
evaluator reported zero replay events and equal restored records; backup/restore
integration tests passed. Hosted Windows/Ubuntu base/extra CI checks the PR without
live source/model requests. The real pilot is recorded separately from synthetic
validation; both source-only inference failures and pending human review are retained.

## Safe diagnostics and a controlled output-budget trial

Implemented on `feat/extraction-diagnostics-trial` after explicit user selection.
Extraction result schema 2 adds fixed safe reasons for completion/JSON/schema/
evidence/cache failures, exposing only a known top-level field for evidence
mismatches. Unknown provider metadata and exception/model text remain hidden.
Original cancellation identity, counters, cleanup, whole-output rejection and
matching contracts are preserved. Native extraction schema/prompt were compared
against the baseline and matched; source-cache keys change through result-schema
binding without database migration or automatic refresh.

The same two public pilot revisions were extracted once each with the same model,
prompt, hints and 60-second deadline, increasing only the output cap from 1,024 to
2,048 tokens. A separately explicit two-call/4,096-output-token window ran in an
isolated copy; the original database hash, sources and prior charges were verified
unchanged. Both new responses passed JSON/schema then failed evidence validation
in `required_qualifications`, with 1,255/1,056 reported output tokens. Both charges
remain, zero extraction was cached, and backup/restore matched. Initial failure
causes remain unknown rather than being relabeled. Hint coverage was 0/2 initial
description words; this is a prospective input-improvement hypothesis, not a proven
cause or repaired response. See [docs/EXTRACTION-DIAGNOSTICS.md](docs/EXTRACTION-DIAGNOSTICS.md).

Validation: Ruff lint/format passed; the offline base suite passed 1,108 tests
(three optional-provider modules skipped), and the approved Ollama variant passed
1,181 tests. Forty added cases cover safe diagnostics and rejection boundaries.
Source/wheel build and isolated wheel checks passed with and without the extra.
The unchanged synthetic evaluator ran 16 cases with zero model calls, zero replay
events and a matching backup/restore; assistant-authored labels still await human
review. The separate live trial produced two rejected extractions, not a model
quality success.

## Distributed extraction passages and bounded follow-up

Implemented on `feat/extraction-description-hints` after user continuation.
Extraction prompt v3 samples exact sentence/line passages across the description
with a 512-code-point hint cap and at most one title/location hint each. Original
source fields and strict whole-response validation remain authoritative, including
valid quotes outside hints. Two streaming passes avoid retaining all candidates;
input bytes/hashes and full cache bindings include the changed prompt/input.
Native response and result/outer/database schema versions stay unchanged; old
cache rows are retained. Matching keeps the legacy selector and its contracts.

The same two public revisions gained ten description passages each under the
unchanged 12-hint setting, versus zero/two description words before. A distinct
two-call/4,096-output-token window ran on an isolated database copy with the same
installed model, 2,048-token output cap and 60-second deadline. One response failed
evidence validation in `required_qualifications`; the other timed out. Both charges
remain, with no successful cache entry or quality improvement established.
Original database hashes/budgets and source/decision tables were preserved, and
backup/restore matched. Human source review remains pending. See
[the selection contract and complete negative trial record](docs/EXTRACTION-PASSAGES.md).

Offline validation: 1,130 base tests passed (three optional-provider modules
skipped), and 1,203 passed with the approved Ollama extra; 22 cases were added.
Ruff lint/format, source/wheel build and isolated base/extra wheel checks passed.
Native response schema and legacy matching selector/source comparisons matched.
The unchanged synthetic evaluator ran 16 cases with zero model calls, zero replay
events and backup/restore equality; assistant-authored labels await human review.
Default tests and CI perform no live inference.

## Source-bound extraction reference preparation

Implemented on `feat/extraction-review-pack` after user continuation.
`jobs extraction-review --template` exports the selected source, bounded quote aids
and a schema-1 reference whose expected fields/reviewer/date remain null. The
separate `--review` path checks job/revision/fingerprint, exact source, full native
schema and every passage/fact, including pending/explicit-empty evidence. Local
declarations have explicit provenance and never authenticate a human or establish
semantics. Null remains unknown, never an annotated negative. Reports expose fixed
field states and hashes, without scores or automatic downstream consumption.

Generation/loading are bounded to 1 MiB; source fields are refused rather than
truncated. Malformed/duplicate/nonfinite JSON, invalid metadata and stale/evidence
failures use safe diagnostics. Both paths read one revision without provider,
fixture, cache, budget, migration or collection-recovery operations. The domain
service and small CLI module preserve the package boundaries. Existing extraction,
matching, source/cache/budget contracts and dependencies remain unchanged.

Three public pilot documents were prepared under ignored local state with all 45
expected fields unknown, null reviewer/date and pending status. All three prior
database hashes were unchanged; zero model calls or collection requests occurred.
The previous failed trials remain recorded. Human annotation and later model
evaluation remain pending; this is a Phase 2 review aid, not the Phase 6 hybrid
benchmark or a numerical quality gate. See [the guide](docs/EXTRACTION-REVIEW.md).

Verification passed 1,169 base tests (three optional-provider modules skipped) and
1,242 with the approved Ollama extra, including 39 added cases. Ruff lint/format,
offline source/wheel builds and isolated base/extra wheel checks passed. Tests
cover source/schema bindings, all quote kinds, unknowns, metadata/provenance,
safe errors, the 1 MiB LF/CRLF boundary, real CP1252 subprocess output and read-only
database bytes. The unchanged synthetic evaluator ran 16 cases with zero model
calls, zero replay events and backup/restore equality; its assistant-authored
labels still await human review. CI adds command-help validation without inference.

## Offline extraction-reference evidence replay

Implemented on `feat/extraction-reference-replay` after user continuation.
The optional `--response-fixture` on `jobs extraction-review --review` reuses the
strict native extraction validator and a separate single-use bounded byte adapter.
Reference/source/schema checks precede response access; input limits precede its
read. Revision, nested reference and limit snapshots survive caller mutations
across awaits. Safe reports bind exact complete bytes, current full request/limits,
reference contents, comparison version and Python/Pydantic runtime. Oversized or
unavailable data has no claimed full digest; historical generation stays unverified.

Pending references are not compared, and null expected fields never become
agreement or negative labels. Known fields compare exact evidence multisets,
ignoring confidence/order but retaining multiplicity and empty/quoted distinctions.
Valid alternatives are differences to review, not semantic errors. Unsupported
candidate evidence in any field rejects the whole response. There are no quality
scores, inferred labels, approvals, model calls, retries or persistent state/cache/
budget writes. Legacy fixture/native/prompt/cache contracts are preserved.

Four CLI paths were demonstrated on existing assistant-authored synthetic fixtures
in a new disposable database: pending, same evidence, valid different evidence and
malformed JSON rejection. Review/replay preserved database bytes; backup/restore
matched. All three real database hashes and three real reference files remained
unchanged. Real annotations stay pending, and old failed model responses were not
reconstructed from envelopes. See [the replay guide](docs/EXTRACTION-REPLAY.md).

Verification passed 1,209 base tests (three optional-provider modules skipped) and
1,282 with the approved Ollama extra, including 40 added cases. Ruff lint/format,
offline source/wheel build and isolated base/extra wheel checks passed. Tests
cover safe native failures, unknown/pending gates, exact comparisons, byte limits,
single-read digests, full request hashes, mutation across awaits, CP1252 output,
legacy fixture behavior and read-only SQLite. The unchanged synthetic evaluator
ran 16 cases with zero model calls, zero replay events and backup/restore equality;
its assistant-authored labels still await independent human review. This remains
a Phase 2 review aid; broader semantic/model and Phase 6 evaluations are pending.

## Experimental quote-ID wire contract (fixtures only)

Implemented on `feat/quote-id-extraction-contract` after user continuation.
`jobs quote-extraction --catalog` exports a source-bound catalog, wire schema and
all-unknown template. The separate `--response-fixture` mode accepts only known
quote IDs under the exact catalog hash. Code resolves selected text/offsets from
validated entries rather than repairing arbitrary native quotations or asking for
offset calculation. The catalog binds job/revision/fingerprint/full source and
ordered unique entries; every entry is checked, even if not selected.

Wire schema/prompt `job-quote-ids-v1` stay separate from the legacy native mode.
Unknown/stale/duplicate-within-field IDs, wrong types, malformed/missing/extra/
reviewer/score fields reject the whole output. Null and explicit-empty states
remain distinct. Resolved facts have unknown confidence, mandatory review and
null reviewer/date; selected categories/empty claims remain semantically unverified.
Snapshot/input/single-read/byte/request/wire/resolved-schema/runtime provenance,
safe diagnostics and original cancellation identity are preserved. No inference,
cache, budget, migration, collection recovery or dependency is added. Existing
native/prompt/cache/reference/filter/matching contracts remain unchanged.

The synthetic demonstration resolved an assistant-selected ID exactly, rejected
an unknown ID and wrong catalog, and passed the resolved member through the old
native validator while retaining a pending reference. Three public catalogs were
exported with 12 quotes each and no fixture read/model call. Four database hashes
and three real reference files were preserved; backup/restore matched. Human
annotation and model compatibility/quality remain pending. See
[the contract and demonstration](docs/QUOTE-EXTRACTION.md). This is an experimental
Phase 2 contract, not live validation or advancement of the Phase 3/6 gates.

Verification passed 1,295 base tests (three optional-provider modules skipped) and
1,368 with the approved Ollama extra, including 86 added cases. Ruff lint/format,
offline source/wheel builds and isolated base/extra wheel checks passed. Coverage
includes every field/unknown reference, metadata/schema/cardinality/source bounds,
Unicode/CP1252, empty catalog/set handling, mutation across awaits, safe failures,
cancellation and unchanged SQLite bytes. The unchanged 16-case synthetic evaluator
made zero model calls/replay events and matched backup/restore. Test expectations
remain assistant-authored, not independently reviewed model-quality annotations.
CI adds help and installed-wheel fixture resolution without live inference.

## Experimental quote-ID local integration (explicit budget required)

Implemented on `feat/quote-id-local-ollama` after user continuation. The separate
`jobs quote-extraction-local --ollama` requires configured local settings and a
persistent inference budget. It snapshots source/settings/limits/policy, checks
input and empty catalogs before writers, then reserves one attempt and the output
ceiling through a fresh existing budget gate before SDK/preflight. Shared windows,
frozen policies, charged failures/cancellation, no writer lock across awaits and
separate provider-counter provenance retain the existing budget contracts.

Strict ID resolution rejects whole malformed/unsupported responses without repair,
fallback or partial facts. Reports bind request/catalog/schemas/settings/runtime;
model identity remains unverified and all resolved output requires review.
Fixture/native/cache/source/collection behavior and approved dependencies remain
unchanged. Only existing budget writes/additive migrations occur, without recovery.
No cache, profile sharing, model download, scheduling or live inference was added
to the default workflow or CI. The ignored synthetic guard demonstration made
zero provider attempts for missing budget, zero quota, empty catalog and input
limit; original database/reference hashes were preserved.

Offline verification passed 1,324 base tests (four optional-provider modules
skipped) and 1,410 with the approved Ollama extra, including 42 added cases.
Coverage includes mocked SDK/HTTP schema transmission and client cleanup,
reservation timing/shared quotas, cancellation, timeout, snapshots, safe failures,
source preservation and backup/restore. Ruff lint/format, source/wheel builds,
isolated base/extra wheel checks and the unchanged 16-case synthetic evaluator
passed for this milestone. No model trial or measured extraction-quality
improvement is claimed. Labels remain assistant-authored with human review pending;
Phase 3/6 gates remain pending. See [the local guide](docs/LOCAL-QUOTE-EXTRACTION.md).

## Phase 3: conditional LangGraph workflow and preparation

Delivery order is now governed by [P0–P7](docs/PRODUCT-PLAN.md), which advances the
personal interface and tracking before this advanced orchestration backlog.

The real-source operational pilot is recorded above; it does not satisfy
model-quality or human-review gates by itself.

Wrap stable services in a single explicit graph. Route only new/materially changed or deliberately invalidated analyses to LLM calls. Skip excluded and explicitly ineligible cases; preserve uncertain cases. Produce personalized plans for 2, 5, 10 and 20 hours with all requested preparation categories and attributable company-specific claims. Add a local notification payload contract containing job details, dates, eligibility, score/coverage, compensation source, strengths, gaps, preparation, priority, and official application link.

Gate: mocked graph end-to-end tests cover every branch, cache invalidation, prompt-injection attempts, LLM failure, and budget exhaustion. Persist before scheduling delivery. No unconstrained tool-using agent or multi-agent layer.

## Phase 4: automation and notifications

The personal pilot first needs P5's explicit bounded refresh and P7's repeatable
operation. The external delivery/always-on automation scope below remains later.

Add a transactional outbox, Telegram, email and local delivery implementations, immediate priority alerts and configurable daily/weekly digests. Separate event generation from delivery retries and channel state. Implement scheduled CLI execution with a single-run lock, Docker packaging with a persistent volume, redacted monitoring and backup/restore instructions. Extend CI with delivery automation for versioned Docker/release artifacts and the selected deployment target. Do not select a paid hosting provider implicitly.

Gate: provider mocks verify complete payloads, retry/deduplication behavior, digest boundaries, per-candidate/channel keys, quiet periods if configured, daylight-saving transitions, and crash recovery. Document the unavoidable external-delivery retry window. Validate credentials only through explicit user configuration.

## Phase 5: dashboard and application tracking

Selected work is advanced into [product milestones P1–P4](docs/PRODUCT-PLAN.md).
P1 uses the approved optional Streamlit interface over application services. Deliver
exploration, explanations, confirmed profile/preferences and manual tracking first.
No framework/package or shared-server security is approved merely by naming it here.

Manual statuses include discovered, shortlisted, applied, interview scheduled,
technical assessment, rejected, offer received, withdrawn and archived. Preserve
status history. Capture interview topics, difficulties and preparation outcomes
in separate records that can inform plans without modifying verified profile
facts. Broader preparation and notification integration remain later work.

Gate: service-level tracking tests plus a dashboard smoke check; profile edits invalidate relevant analyses; archive/reject actions do not alter source lifecycle evidence. No automated applications or outbound recruiter contact.

## Phase 6: evaluation and productization

Personal release criteria are [R1–R11](docs/PRODUCT-PLAN.md#personal-release-acceptance-checklist-planned-none-marked-complete).
They do not satisfy the model-quality or authenticated shared-pilot gates below.

Extend the annotated benchmark with provenance, evidence spans, eligibility labels, and a held-out split; keep synthetic and real-source cases distinguishable. Compare hybrid analysis and the Phase 1 keyword baseline on the same data and policy. Report relevant-detection precision/recall and false-negative rate, eligibility accuracy, evidence grounding, score consistency, duplicate delivery rate, latency and observed LLM cost per job. Define treatment of ambiguous/unknown labels and actual-versus-estimated cost explicitly. Repeat stochastic analysis on fixed inputs to measure score variance; do not promise deterministic model outputs.

Set numerical quality targets only after baseline measurement. Gate paid/hosted expansion on source permissions, observed quality/cost, and a separate SaaS design covering authentication, tenant isolation, PostgreSQL migrations, private documents, quotas, deletion/export, operational security and monitoring. Avoid claiming commercial readiness from a successful personal MVP.
