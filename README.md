# Career Intelligence Agent

A personal job monitoring and career recommendation system, designed to grow into a maintainable product. Discover official opportunities, retain their history, explain candidate relevance, and support interview preparation. Applications always remain a manual action.

## Current status

**2026-12-02 architecture approval (G0):** the user accepted the React/TypeScript
SPA + local FastAPI architecture, the UX0–UX6 sequence and the first read-only UX1
slice in [ADR 0001](docs/adr/0001-career-workspace-frontend.md). The
[UX0 review](docs/PRODUCT-REORIENTATION.md) retains the capability inventory and
acceptance criteria. The user also approved the [exact dependency lot G1](docs/UX1-DEPENDENCIES.md)
on 2026-12-02. The first [Career Workspace](docs/CAREER-WORKSPACE.md) now implements
seven routes, local light/dark themes and read-only opportunities through an optional
FastAPI adapter. The user then approved [UX2a search Copilot](docs/SEARCH-COPILOT.md):
conversation, corrected criteria, immutable preview, explicit save and separate
refilter now use the existing P2 services when `--edit-profile` is enabled. This
remains lexical, with temporary dialogue and no new storage or inference.
Application tracking and roadmap remain unavailable; Streamlit is retained.
Earlier release obligations remain.

**Product direction approved on 2026-11-30:** deliver a complete local browser
journey for personal job searching from January 2027, then prepare a pilot for
other users after authenticated data isolation is designed and tested. Profile/CV
confirmation, search preferences, opportunities, an overview and manual application
tracking are the planned product. **P1 now provides a read-only local opportunities
dashboard** with search, filters, pagination, details and source freshness. **P2 adds
validated private profile/search forms with preview and explicit save**. CV import
and application tracking remain planned. See the
[dashboard guide](docs/DASHBOARD.md) and [product delivery plan](docs/PRODUCT-PLAN.md)
for the implemented slice and release criteria. [Profile editing](docs/PROFILE-EDITOR.md)
is opt-in through the local launcher; CV import was next in the earlier sequence
and now follows the approved UX sequence and its separate parser review gate.
P1b now restores supported source headings/lists/bold without changing offer text
and adds free-order, accent-insensitive word search alongside legacy phrase search.
This remains lexical search, with no semantic model or automatic synonym expansion.
See [description and search behavior](docs/READABILITY-SEARCH.md).
The [usability update](docs/DASHBOARD-USABILITY.md) adds icon navigation, profile
tabs, native light/dark themes and an explicit saved-profile-to-filtered-results
journey. That increment initially selected explicit discovery matches, with
uncertain offers available separately through counts and explanations.
The subsequent [search conversation](docs/SEARCH-ASSISTANT.md) replaces emojis with
monochrome glyphs, opens with a minimal local dialogue, proposes editable criteria
with optional questions, and defaults to exploration including uncertain offers.
Its interpretation is lexical, not a semantic chatbot; no model is called.
The June 2027 school-year horizon is a planning input, not a
verified qualification or employment availability date.

**Phases 1, 2.1, 2.2a–c, 2.3a–d, 2.4a–c and 2.5a–f are merged.** The deterministic MVP includes discovery, history, filtering, recovery and synthetic evaluation. Matching evaluates nine reviewed dimensions and ranks selected opportunities on comparable dimensions. Compensation keeps employer disclosures, benchmarks and estimates separate, with exact amounts/source-backed annualization; explicit compatible employer totals can now be compared with configured target/fallback goals. Unknowns stay visible and comparisons do not exclude jobs or change matching. Proposals support offline replay and opt-in local Ollama with sharing disabled by default. Live matching quality remains unmeasured. The 39 watchlist companies remain disabled. Anthropic now has a measured one-time public-API pilot; recurring collection stays disabled. Extraction reports safe failure diagnostics and prompt v3 distributes bounded passages across descriptions, retaining matching's existing hints. All real-source trials remain unsuccessful: the v3 follow-up produced an evidence rejection and a timeout. Human review and broader model-quality validation remain pending. See [the passage experiment](docs/EXTRACTION-PASSAGES.md), [the diagnostic trial](docs/EXTRACTION-DIAGNOSTICS.md) and [the initial pilot](docs/REAL-SOURCE-PILOT.md).

Start with [ARCHITECTURE.md](ARCHITECTURE.md) for design decisions and [ROADMAP.md](ROADMAP.md) for independently testable milestones and MVP acceptance criteria. [AGENTS.md](AGENTS.md) defines implementation rules for future contributors.

`jobs extraction-review` now prepares source-bound annotation documents and checks
their citations offline without changing source/cache/budget state. Three public
pilot documents are ready for annotation, with all fields unknown and human review
pending. This is preparation for evaluation, not measured model quality. See
[the reference guide](docs/EXTRACTION-REVIEW.md).
An explicit `--response-fixture` now supports [offline evidence replay](docs/EXTRACTION-REPLAY.md),
keeping pending/unknown references outside comparison and making no model calls.

`jobs quote-extraction` adds an experimental fixture-only alternative: select
source passage IDs and resolve their exact quotations/offsets deterministically.
It runs only on selected response files; model quality remains unvalidated.
See [the quote-ID contract](docs/QUOTE-EXTRACTION.md).

The separate `jobs quote-extraction-local --ollama` connects that contract to the
approved local adapter with a mandatory persistent budget. SDK/HTTP checks are
mocked; no live model quality is established. See
[activation, reservations and failure behavior](docs/LOCAL-QUOTE-EXTRACTION.md).

## Source organization

`src/career_intelligence/` groups code into `collection`, `persistence`, `analysis` (including matching and compensation), `providers`, `cli`, the optional `ui`, `shared`, `evaluation` and `workflows`. Configuration models remain in `config.py`. See the [implemented layout and import boundaries](ARCHITECTURE.md#2-package-layout) before adding a module. The CLI entry point stays `career_intelligence.cli:main`; internal Python imports use the new package paths.

## Delivered CLI baseline

Phase 1 delivered a deterministic, single-user Python CLI:

1. Load validated YAML settings, company sources, and candidate filtering preferences.
2. Collect public postings from configured Greenhouse boards, with bounded requests and isolated failures.
3. Normalize records into a common Pydantic schema, preserving unknowns and source evidence.
4. Persist postings, revisions, collection outcomes, and change events in SQLite.
5. Detect new, changed, missing, and reappearing postings without treating source failures as closures.
6. Explain conservative role, location, and explicit seniority filters, while keeping uncertain opportunities visible.
7. List opportunities and changes in the terminal or export JSON, with repeatable offline fixture replay.

Phase 1 requires no LLM, hosted service, API key or external notification
credentials. Terminal results remain the implemented local reporting surface.
Selected dashboard/profile/tracking work is now prioritized in the
[personal product milestones](docs/PRODUCT-PLAN.md#independently-testable-delivery-sequence).
External notifications, shared hosting and advanced automation remain later work.

## Installation and commands

For the optional browser view, install the approved dashboard extra and select
the workspace from the terminal:

```text
uv sync --locked --dev --extra dashboard
uv run --locked --offline --extra dashboard python -m career_intelligence.ui --config conf/settings.yml
```

Open `http://127.0.0.1:8501`. This reads an existing database; it never collects
or invokes a model automatically. See [the dashboard guide](docs/DASHBOARD.md)
for fixture setup, current-filter explanations, launch options and limitations.

Use **Python 3.12** and **uv 0.12.12**. The first supported Python range is deliberately limited to 3.12 until additional versions are tested. Install uv through the [official installation instructions](https://docs.astral.sh/uv/getting-started/installation/). The exact uv version is required by `pyproject.toml`; `.python-version` selects Python 3.12.

From the repository root (PowerShell or a POSIX shell):

```text
uv sync --locked --dev
uv run --locked --offline career-intelligence --help
uv run --locked --offline career-intelligence --version
uv run --locked --offline career-intelligence config validate --config conf/settings.yml
```

Initial synchronization downloads dependencies and may provision Python if needed. Once installed, the CLI works offline and needs no API keys. Alternatively use `uv run --locked --offline python -m career_intelligence ...` with the same arguments.

Successful validation writes one JSON record to stdout:

```json
{"event": "configuration_valid", "schema_version": 1, "company_count": 39, "enabled_source_count": 0}
```

Validation errors return code `2` and a JSON diagnostic on stderr, without private input values or YAML excerpts. Invalid command syntax also returns `2` with argparse usage text. Validation does not create the database or connect to sources.

## Dependencies

Runtime and development versions are pinned with hashes in `uv.lock`. Use `uv sync --locked` rather than resolving versions on each installation.

| Purpose | Proposal |
| --- | --- |
| Data and configuration validation | Pydantic |
| YAML parsing | PyYAML, using safe loading |
| HTTP transport | HTTPX |
| Persistence | SQLAlchemy with Python's SQLite driver |
| CLI, retry logic, text extraction, logging | Python standard library |
| Development checks | Pytest and Ruff |
| Package build backend | uv_build, matching the pinned uv toolchain |

The user approved the Phase 1 dependency set on 2026-11-25 and the optional local Ollama dependency set on 2026-11-27. `uv sync --locked --dev --extra ollama` installs pinned LangChain Core/Ollama integrations and their locked transitive dependencies. The default installation stays independent of those packages. See the [dependency review](docs/OLLAMA-DEPENDENCIES.md). LangGraph remains planned for Phase 3.

## Offline structured-extraction contract

Optional `--cache` retains successful source-only extractions locally and revalidates hits without another provider attempt. `--refresh-cache` explicitly recomputes; cached Ollama also requires a declared model digest. Uncached extraction remains read-only when no inference budget is configured. See [the cache guide](docs/EXTRACTION-CACHE.md) for disposable commands, schema migration, failure behavior and limits.

Configured `inference_budget` windows reserve persistent attempt slots and requested output-token ceilings before CLI Ollama extraction or matching. Cache hits and deterministic commands do not consume quota. `budget show --config ...` reads reservations and strictly validated provider-reported token observations, with separate coverage and known subtotals. Counts remain unknown when unavailable; cost stays null. See [the budget guide](docs/INFERENCE-BUDGETS.md) and [provider telemetry (2.5c)](docs/PROVIDER-USAGE.md). Explicit [cache retention](docs/CACHE-RETENTION.md) previews bounded batches and deletes only with `--apply`. Opt-in [private proposal caching](docs/MATCHING-CACHE.md) now revalidates bound unreviewed matching drafts; sharing stays disabled by default. Separate [private-proposal retention](docs/MATCHING-RETENTION.md) previews bounded batches via `cache prune-matching`; deletion requires `--apply`. Pricing, automatic expiry/size caps and ledger retention remain planned.

After persisting the synthetic Greenhouse fixture, take the Research Engineer job ID from `jobs list` and validate its prepared response against revision 1:

```text
uv run --locked --offline career-intelligence jobs extract --config conf/settings.yml --job-id JOB_ID --revision 1 --response-fixture tests/fixtures/extraction/initial-response.json
```

Every extracted fact needs an exact quoted span from the named posting field. Unknowns stay null; explicit empty collections require evidence. Invalid output is rejected in full, and extraction never modifies collected facts, filter decisions or candidate data. The command only replays a local response, with no model calls. See [the extraction guide](docs/EXTRACTION.md) for the disposable demonstration, schema, limits, failure statuses and remaining provider work.

For explicitly configured local inference, install the optional extra, set `ollama.model` in local settings, and replace the fixture flag with `--ollama`. Run with `uv run --locked --offline --extra ollama career-intelligence jobs extract --config conf/demo.local.yml --job-id JOB_ID --ollama`. The [local-provider guide](docs/EXTRACTION.md#optional-local-ollama-21b) describes the trusted loopback server, cloud-disabled daemon, supported model requirements, resource bounds and opt-in live checks. No model is downloaded automatically and candidate profiles are excluded from requests.

To reproduce the isolated synthetic trial, use `uv run --locked --offline --extra ollama python scripts/smoke_ollama.py --live --model YOUR_LOCAL_MODEL --timeout 120`. It requires explicit opt-in, reads a fixed public fixture and creates its own temporary database. See [the measured smoke record](docs/LOCAL-SMOKE.md), including unsuccessful trials and limitations. Prompt v2 provides bounded source-position hints while retaining strict quotation validation.

## Configuration and privacy

The repository includes:

- `conf/profile.example.yml`: synthetic candidate data documenting the profile contract.
- `conf/profile.local.yml`: intended ignored path for your private copy; not included in the repository.
- `conf/companies.yml`: extensible company watchlist, source identifiers, and enabled flags. Companies without validated connectors remain disabled with a reason.
- `conf/settings.yml`: database path, collection limits, filter policy, and source reconciliation policy.
- `conf/scoring.yml`: planned for Phase 2; not present yet.
- `.env.example`: variable names and placeholders only; credentials are read from the environment.

Profile configuration supports education and graduation dates, availability, employment episodes and apprenticeship status, skills and evidence, projects, target roles, ordered locations, compensation target and fallback, and explicitly known languages and work rights. Omitted candidate fact lists remain null; an explicitly empty list remains empty. No personal details belong in application logic or committed test fixtures.

Education completion and ongoing/ended employment can be stated explicitly with `status_as_of` and evidence references. Defaults remain unknown; the application does not infer these states from an expected graduation or missing end date. See [dated facts and compatibility](docs/ELIGIBILITY-V2.md) before configuring them.

Copy `conf/profile.example.yml` to `conf/profile.local.yml`, replace the synthetic facts, then set `profile_file: profile.local.yml` in your local settings copy (for example `conf/settings.local.yml`, also ignored). Relative profile, company and database paths are resolved against the settings file's directory, independent of the working directory. `.env.example` documents future variables only: this milestone does not read `.env` files.

Dates accept `YYYY`, `YYYY-MM` and `YYYY-MM-DD` text and preserve precision; quote a year such as `"2028"` so YAML does not treat it as an integer. Unknown facts use null. The loader rejects unknown fields, duplicate keys, aliases, custom YAML tags, invalid dates/limits and files larger than 1 MiB. It accepts UTF-8 with or without a byte-order mark.

Companies can be added without a connector when `disabled_reason` explains why collection is disabled. An enabled source requires a unique key, provider `greenhouse`, a board token and an attributable HTTPS careers URL. Other provider names can be documented as disabled future integrations.

## Reviewed eligibility

`jobs eligibility --template` prepares an unreviewed requirements document bound to a job revision and current profile. After reviewing the source quotes and requirement meanings locally, assess it with an explicit calendar date:

```text
uv run --locked --offline career-intelligence jobs eligibility --config conf/settings.local.yml --job-id JOB_ID --requirements data/review.local.yml --as-of 2026-11-28
```

The scoped result is `eligible`, `potentially_eligible`, `uncertain` or `not_eligible`, with rule evidence, reasons and hashes. Missing facts remain unknown; no model or network is invoked and SQLite is unchanged. Status applies only to reviewed constraints and does not certify legal eligibility. See [the eligibility guide](docs/ELIGIBILITY.md) for a complete synthetic demonstration, supported rule types, review/completeness assertions and remaining limitations.

Schema-2 reviews add `all_of` / `any_of` groups, per-branch explanations and degree completion/window conditions evaluated on the same qualification. Flat schema-1 reviews remain accepted. [The schema-2 guide](docs/ELIGIBILITY-V2.md) documents the limits and four-valued logic; a failed alternative cannot reject a passing or unresolved route.

New templates and assessments use schema 3. [Scoped degree-equivalence reviews](docs/DEGREE-EQUIVALENCES.md) can explicitly accept or reject a pairing between one education entry and one accepted label in one rule. Schema-1/2 reviews remain accepted without mappings. An equivalence never supplies completion or transfers to another rule; unreviewed alternatives remain unknown.

## Reviewed multidimensional matching

`jobs match` binds a local review to a job revision, current profile and explicitly selected policy. It computes component scores from five rubric anchors and aggregates nine dimensions deterministically. Unknowns stay null; zero-weight or low-confidence dimensions do not contribute, and insufficient weight coverage withholds the overall score. The result describes configured fit, not hiring probability or eligibility.

```text
uv run --locked --offline career-intelligence jobs match --config conf/matching-demo.local.yml --job-id JOB_ID --policy conf/matching.example.yml --template
uv run --locked --offline career-intelligence jobs match --config conf/matching-demo.local.yml --job-id JOB_ID --policy conf/matching.example.yml --review data/matching-demo/review.local.yml
```

See [the matching guide](docs/MATCHING.md) to prepare those synthetic demo files and review the evidence. The [example policy](conf/matching.example.yml) is not personalized or calibrated. Reviewed scoring calls no model, persists no analysis and does not rank all jobs or alter source/filter/application state.

For the response contract, `jobs match --response-fixture tests/fixtures/matching/proposal.json` replaces `--template`/`--review` using the same config/job/policy arguments. It emits an envelope with input/response hashes, prompt version and an unreviewed `draft_review`, without a score. Both the envelope and its draft are refused as an approved review. See [the proposal guide](docs/MATCHING-PROPOSALS.md) for local replay, budgets and the mandatory review boundary.

`jobs match --ollama` additionally requires configured Ollama plus explicit `matching_local.share_profile: true` and a list of scalar profile fields. It sends only that selection to the validated loopback provider and rejects references to unshared fields. The shipped settings share nothing. See [the local matching guide](docs/LOCAL-MATCHING.md) before enabling it; tests/CI use mock transport, with no real matching inference or private-profile transmission performed for this milestone.

To compare up to 64 selected reviewed opportunities, use `jobs rank --config ... --policy ... --review first.local.yml --review second.local.yml`. Scores are recomputed against current revisions, profile and policy. Only identical included dimension sets share a ranking; insufficient coverage stays unranked and stale/invalid inputs are isolated. This command calls no model and changes no state. See [the ranking guide](docs/RANKING.md) for comparison groups, ties and partial-result exit codes.

## Reviewed compensation

Reviewed compensation now also supports explicit package membership and alternatives through `--packages-template` / `--packages-review`. Each relationship requires source evidence; individual bound checks neither sum components nor select an offer. See [the package review guide](docs/COMPENSATION-PACKAGES.md).

`jobs compensation --config ... --job-id JOB_ID --template` prepares an unreviewed source-bound document. After local review, `--review PATH` reports separate employer components, external benchmarks and estimates. Exact decimal strings preserve ranges and unknowns; recurring rates annualize only with explicit source-backed payment counts. No components are summed, no FX/tax/equity value is inferred, and no profile/filter/matching/database state changes. See [the compensation guide](docs/COMPENSATION.md) for the disposable example and normalization limits.

Add `--compare-policy conf/compensation-comparison.example.yml` to a reviewed assessment to compare each explicit employer total with the current profile's target and fallback independently. The selected policy defines gross/net and guaranteed/variable/target compatibility; no basis or FX conversion is assumed. Base pay, benchmarks and estimates never replace an unknown total, and alternatives remain separate. See [the comparison guide](docs/COMPENSATION-COMPARISON.md); the example policy is synthetic, not a personal recommendation.

## Preview job collection

Run a synthetic Greenhouse response through the normalizer offline:

```text
uv run --locked --offline career-intelligence collect --config conf/settings.yml --fixture tests/fixtures/greenhouse/initial.json
```

For a live preview, use a local settings and watchlist copy. After reviewing the official board and its applicable access conditions, add an enabled source under its company in `companies.local.yml` and remove that company's `disabled_reason`. Point `settings.local.yml` at the local watchlist. Select a single enabled source by its configured key:

```text
uv run --locked career-intelligence collect --config conf/settings.local.yml --live --source SOURCE_KEY
```

Omitting `--source` processes every enabled source sequentially. The connector uses the public Greenhouse list endpoint with full descriptions, a run deadline, rate limits and bounded retries. It preserves available source facts and emits JSON null for unknown facts. Publication time and source update time have separate fields. [Greenhouse Job Board API](https://docs.greenhouse.io/job-board.html#list-jobs).

The preview writes normalized records and a status per source to stdout. Structured issue summaries go to stderr. A complete preview exits with `0`. A partial preview or a mix of successful and failed sources exits with `3`. An entirely failed preview exits with `1`. Invalid arguments or configuration exit with `2`. The preview keeps evidence in memory and creates no database.

## Persist and inspect opportunities

Add `--persist` to collection to save observations to `database_path` from the settings file. The flag works with both fixture replay and live sources.

```text
uv run --locked --offline career-intelligence collect --config conf/settings.yml --fixture tests/fixtures/greenhouse/initial.json --persist
uv run --locked --offline career-intelligence jobs list --config conf/settings.yml --limit 100 --offset 0
```

The job list contains stable internal IDs, first/last observation times, revision numbers and the latest normalized payload. Raw source records are retained in the database for audit. Source identifiers resolve repeated postings, and conservative URL aliases connect postings across sources when company identity agrees. Identifying URL query parameters are preserved. Content changes create immutable revisions, including a return to previously observed content.

Each source commits in its own transaction. A source storage failure rolls back its observations and is recorded separately while other sources continue. Storage errors exit with `1`. A writer lock spans collection and persistence. Another writer fails with a diagnostic, and the operating system releases the lock after a process exits. Keep the persistent lock sidecar beside its database.

Keep private databases and backups under the ignored `data/` directory. An unsupported or unrecognized schema is refused. Read-only listing requires an existing initialized database. Phase 1 retains all source evidence and history until the operator archives the database.

## Backup, restore and evaluation

```text
uv run --locked --offline career-intelligence db backup --config conf/settings.yml --output data/backups/snapshot.sqlite3
uv run --locked --offline career-intelligence db restore --backup data/backups/snapshot.sqlite3 --destination data/recovered.sqlite3
uv run --locked --offline python scripts/evaluate.py
```

Backup and restore validate database integrity and foreign keys, then publish to a new destination. Existing output files are refused. Atomic publication requires a filesystem with hard-link support. See the [operating guide](docs/OPERATIONS.md) for settings, source failures, disposable replay, backup checks, restoration and retention.

The [synthetic benchmark](evaluation/README.md) contains 16 curated descriptions and a keyword baseline. Its committed report records measured quality, latency, replay outcomes and backup/restore equality. Ambiguous cases have a separate accounting. The offline end-to-end test exercises API transport, normalization, storage, lifecycle, filtering, CLI and restore with controlled responses.

## Inspect changes and availability

```text
uv run --locked --offline career-intelligence changes list --config conf/settings.yml
uv run --locked --offline career-intelligence changes list --config conf/settings.yml --since-run RUN_ID --limit 100 --offset 0
```

Events include `new`, `updated`, `missing`, `returned`, `removed_from_source` and `reopened`. Updates include before/after values for changed fields. Every event links to the job and source collection run. `--since-run` returns events from subsequent runs and rejects unknown IDs. Collection summaries include `change_count`.

The default policy requires two consecutive complete omissions spanning at least 24 hours before recording removal from a source. Failed or partial snapshots reset omission counters. An empty or strongly depleted board first needs a distinct later complete poll with the same posting IDs. The configurable depletion threshold is 50 percent. Only confirmed observations from the same source key and scope can contribute absences.

Jobs remain listed while another alias confirms presence. Reappearance restores listed availability and records its transition even when the description is unchanged. Older snapshots cannot overwrite newer reconciliation evidence. The current availability appears separately from the historical revision payload.

The first persistent collection upgrades a version 1 database to version 2 transactionally. Existing postings and evidence are preserved. Existing aliases acquire availability evidence when observed again, and historical revisions receive no backfilled events. Back up existing databases before upgrading.

## Filter and review opportunities

```text
uv run --locked --offline career-intelligence jobs refilter --config conf/settings.yml
uv run --locked --offline career-intelligence jobs list --config conf/settings.yml --decision keep,review --format table
uv run --locked --offline career-intelligence changes list --config conf/settings.yml --format table
```

Persistent collection evaluates current stored jobs using the linked profile and filter policy. Role aliases, location aliases and excluded title seniorities are configured under `filters` in settings. Roles, ordered location preferences and compensation targets come from the profile. Text matching uses complete word sequences and preserves matched evidence.

`keep` identifies opportunities matching the discovery preferences. `review` preserves ambiguous roles or locations and requirements needing interpretation. `exclude` requires a configured incompatible title seniority or an explicitly comparable employer-disclosed total compensation range below the configured floor. A missing junior label never causes exclusion. These decisions support discovery. Comprehensive eligibility and semantic matching follow in Phase 2.

The optional compensation filter uses the fallback threshold when present, otherwise the target threshold. Comparison requires `kind: total_compensation`, `period: annual`, the profile currency, `provenance: employer_disclosed`, a source URL and a source date. Undisclosed pay, base pay alone, estimates, different currencies and ambiguous ranges remain for review when pay filtering is enabled.

JSON includes the decision, configuration hash, filter version, location rank and evidence-bearing reason codes. Table output includes decisions, reason codes and official application links. Location rank follows profile preference order. Decision selection happens before pagination. JSON remains the default format.

Changing the profile or policy creates a different configuration hash. Existing decisions remain auditable. Jobs without a decision for the current revision/configuration show as pending. Selecting decisions requires `jobs refilter` when any current decisions are missing or stale, so unseen jobs are surfaced explicitly.

Schema migration 3 adds the decision table while preserving existing jobs, revisions and events. Persistent collection or `jobs refilter` upgrades an existing schema 1 or 2 database under the writer lock. Back up an existing database before upgrading.

## Verification

Run the same checks used by CI:

```text
uv run --locked --offline python -m ruff check .
uv run --locked --offline python -m ruff format --check .
uv run --locked --offline python -m pytest
uv build --no-build-isolation --offline
uv run --locked --offline python scripts/check_distribution.py
```

Tests use synthetic data and temporary files, reject attempted network connections, and cover configuration validation, date precision, unknown facts, source identity, output redaction, CLI exit codes, Git ignore rules and imports without application-state creation. The distribution check installs the built wheel and locked runtime dependencies in a fresh temporary environment and exercises it outside the repository. Keep only the current wheel in `dist/` for that check.

If the shared Windows temporary folder has restrictive permissions, run Pytest with `--basetemp .pytest_cache/local-run` using a disposable project-local directory. This was needed for local verification on the development machine.

The GitHub Actions workflow also exercises the fixture preview through the installed CLI. A live API check is separate from the offline test suite.

## Long-term scope

The roadmap retains the full product direction: additional ATS and authorized discovery sources; evidence-backed eligibility; independent semantic dimensions and deterministic weighted scores; compensation provenance; 2/5/10/20-hour preparation plans; notifications and digests; application tracking and interview feedback; benchmark evaluation; and eventual SaaS tenancy and deployment design. Unknown pay and ambiguous eligibility remain visible throughout.

## Contribution and CI/CD workflow

The initial documentation baseline was the authorized direct push to `main`. Every subsequent increment uses a dedicated branch and a pull request targeting `main`, starting with `feat/phase-1-1-bootstrap`. Keep one independently testable milestone per PR, and describe the resulting behavior, checks run, and remaining limitations.

`.github/workflows/ci.yml` checks PRs to `main` and pushes to `main`: locked installation, Ruff lint/format, Pytest on Windows and Linux, package build and isolated wheel installation. Actions are pinned to verified commit SHAs with read-only repository permissions. The workflow is defined here; its observed run results are reported on the PR. Configuring required branch checks is a separate repository setting; this change does not claim to enable branch protection.

Phase 1, 2.1 and 2.2a are merged. Phase 2.2b adds reviewed compound conditions and dated attested facts. General equivalence handling, automatic semantic normalization and real-source accuracy evaluation remain planned. Matching follows in 2.3; delivery automation follows in Phase 4 with a separately chosen release target.
