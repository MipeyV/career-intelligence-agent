# Architecture proposal

**Architecture accepted, 2026-12-02 (G0):** the user approved the React/TypeScript
SPA + local FastAPI adapter, the UX sequence and the read-only UX1 slice in
[ADR 0001](docs/adr/0001-career-workspace-frontend.md). The Python architecture
below is retained. [UX0](docs/PRODUCT-REORIENTATION.md) records the inventory and
criteria. The user approved [G1 dependencies](docs/UX1-DEPENDENCIES.md) on 2026-12-02.
The [first read-only workspace](docs/CAREER-WORKSPACE.md) now adds `web/` and an
optional `api/` presentation adapter. Domain, storage and provider contracts remain.

The user approved [UX2a](docs/SEARCH-COPILOT.md) on 2026-12-02. The API now has
opt-in commands over `workflows.profile`: bounded ephemeral search drafts, complete
profile validation, immutable server previews, explicit confirmation and a separate
refilter. Only the three search preference groups can change; no durable dialogue,
onboarding, new schema, provider or dependency is added. Reads remain free of effects.
This introduces a writable HTTP boundary, with exact Origin checks, bounded actual
body reads, revision/context binding and consumed uncertain outcomes; it retains
the existing P2 file locking and atomic replacement service.

Phase 1 architecture and dependencies were approved on 2026-11-25. Phase 1, 2.1, 2.2a–c, 2.3a–d and 2.4a–c are merged, including explicit compensation-goal comparison. The optional Ollama dependency set was approved on 2026-11-27. Offline HTTP-contract validation is complemented by one successful short synthetic job-extraction case on 2026-11-28, with unsuccessful trials recorded separately. Live matching quality and later intelligent services remain to be validated or implemented.

## 1. Design and scope

Reviewed eligibility and matching are deterministic read-only services. Matching adds no dependency or database migration; automatic dimension analysis remains planned.

Use a modular monolith: one Python package, one CLI process, one local SQLite database, and explicit interfaces at external boundaries. Ordinary functions and small services orchestrate Phase 1. Preserve these functions when adding LangGraph later; do not build a custom agent framework now.

Product direction approved on 2026-11-30 brings a local browser application,
profile/CV confirmation and manual tracking forward for personal use from January
2027. P1 implements the read-only opportunities view; P2 adds explicitly enabled
private profile/search editing. CV import and tracking remain planned. Retain the Python
modular monolith and the working CLI; interface adapters call ordinary application
services directly, without CLI subprocesses or optional SDK imports. Add only
packages used by an implemented increment. The [product plan](docs/PRODUCT-PLAN.md)
defines the new delivery order and release checks. The user approved the optional
Streamlit 1.67.0 dependency set on 2026-11-30; see
[the dependency review](docs/DASHBOARD-DEPENDENCIES.md).

The [dashboard usability increment](docs/DASHBOARD-USABILITY.md) retains this
adapter/service split. Filtered results expose an additive union selector and
pre-decision browsing-scope counts in the same bounded database snapshot. UI
navigation and native themes perform no writes; only explicit refilter actions
call the existing saved-profile service. No filter evaluator/hash change occurs.

The [conversation increment](docs/SEARCH-ASSISTANT.md) adds `analysis/search_intent.py`
for bounded lexical proposals, reexported through the existing profile workflow.
`ui/assistant.py` owns transient messages and corrected preferences;
`ui/icons.py`/`ui/labels.py` own static SVGs and literal widget previews. Full profile
validation/save remains in existing services. The opportunity read adds bounded
discovery ordering/title hints and fixed aggregate diagnostics inside one snapshot,
without writing decisions or changing the native evaluator. Optional UI imports
remain inside the UI adapter; no provider, agent framework or SDK is added.

The local pilot has one trusted operator and an explicitly configured workspace.
Do not introduce a process-global candidate/profile or accept database/config paths
from browser input. Durable profile/tracking state belongs behind validated
workspace-scoped services; browser session state is neither persistence nor
authorization. Preserve candidate-independent collection, explicit writes and
current revision/profile/policy bindings. Render untrusted descriptions safely
and do not initiate inference/collection just because the interface reruns.

Future shared use requires server-resolved authenticated ownership on all private
reads/writes, separate budgets/private caches, two-user isolation tests and a
review of existing global filter/cache/budget storage plus export/backup/deletion.
A workspace ID or separate browser tab alone supplies none of those guarantees.
Source-only sharing and database/hosting migrations remain design decisions before
the shared pilot; no tenant isolation, public endpoint or SaaS capability exists
in the current single-user application. School-year planning dates never become
verified profile facts or inferred employment availability.

```mermaid
flowchart TD
    A[Validated YAML configuration] --> B[CLI collection service]
    B --> C[Connector per configured board]
    C --> D[Validated source snapshot]
    D --> E[Normalization and identity resolution]
    E --> F[Transactional revisions and change events]
    F --> G[Deterministic filter decisions]
    G --> H[CLI queries and JSON export]
    F --> I[(SQLite)]
    G --> I
    C --> J[Run and source outcome logs]
```

All collection is independent of candidate preferences. Store postings before filtering, so revised preferences can re-evaluate existing data without refetching or losing previously rejected roles. Job lifecycle status, filter decision, reviewed eligibility/matching, and future application status are separate concepts.

## 2. Package layout

Implemented packages separate domain services from presentation adapters. The React
presentation lives in `web/`; only the optional `api/` adapter imports FastAPI/ASGI:

```text
src/career_intelligence/
    __init__.py               # package version; no runtime I/O
    __main__.py               # python -m entry point
    config.py                 # settings, profile/watchlist models and configuration loading
    api/
        __init__.py           # passive optional adapter
        __main__.py           # explicit operator config/build; loopback, no access logs/proxy trust
        app.py                # local session/body boundary, HTTP/static projections
        search.py             # opt-in ephemeral criteria/preview/confirm/separate-refilter commands
        contracts.py          # explicit browser DTOs, never config/raw records/private paths
        catalog.py            # absence-only stat probe; no creation or fallback workspace
    ui/
        __init__.py           # passive optional adapter package
        __main__.py           # guarded loopback server launch; no data CLI subprocess
        dashboard.py          # optional Streamlit opportunities/navigation adapter
        profile.py            # optional native profile draft/preview/confirmation forms
        assistant.py          # bounded local conversation and corrected preference confirmation
        icons.py              # fixed owned monochrome SVGs; no source-driven geometry
        labels.py             # literal widget previews without rich syntax execution
    cli/
        __init__.py           # stable career_intelligence.cli:main entry point
        app.py                # argparse commands and orchestration
        extraction_review.py  # read-only source reference export/validation composition
        quote_extraction.py   # separate fixture and explicitly gated local quote-ID commands
        cache.py              # explicit cache-retention argument/result composition
        presentation.py       # terminal tables
    collection/
        models.py             # posting/snapshot contracts and connector protocol
        http.py               # bounded transport, pacing and retries
        greenhouse.py         # official board adapter and fixture replay
        service.py            # sequential collection preview
    persistence/
        profile.py            # private file snapshots/atomic save and bounded explicit refilter
        opportunities.py      # one read-only bounded query snapshot, counts and source health
        sqlite.py             # identity, revisions, lifecycle, queries and filter persistence
        backup.py             # verified SQLite backup/restore
        extraction_cache.py   # bounded transactional derived-response cache
        matching_cache.py     # separate potentially private unreviewed proposal cache
        cache_retention.py    # explicit keyset batches; preview or atomic deletion
        inference_budget.py   # transactional shared reservations and read-only usage
        provider_usage.py     # bounded scalar observations and SQL aggregation
    analysis/
        search_intent.py      # configured lexical preference proposals, no semantic model
        filtering.py          # conservative deterministic discovery filters
        extraction.py         # quoted extraction validation and provider-neutral orchestration
        extraction_review.py  # bound local reference documents; no provider or scoring
        extraction_comparison.py # mechanical exact evidence differences; no quality score
        quote_extraction.py   # versioned source catalog, ID wire schema and exact resolution
        eligibility.py        # locally reviewed requirements and scoped assessment
        matching/
            service.py        # reviewed dimensions, evidence and deterministic aggregation
            proposals.py      # unreviewed proposals and explicit fixture/local provider selection
            ranking.py        # comparable current reviewed assessments
        compensation/
            service.py        # separate pay origins and exact decimal normalization
            comparison.py     # explicit employer totals against configured goals
            packages.py       # reviewed memberships, alternatives and individual bound checks
    providers/
        contracts.py          # structured request/protocol and safe provider errors
        fixture.py            # bounded replay and separate single-use byte snapshot
        ollama.py             # optional local adapter; lazy SDK imports
        budgeted.py           # provider-neutral reserve/finish protocol wrapper
        usage.py              # strict raw Ollama telemetry decoding; no SDK import
    shared/
        opportunities.py      # strict bounded query/result contracts and safe query error
        analysis_cache.py     # separate extraction and full-profile proposal identities
        cache_retention.py    # strict cutoff, batch and retention-report contracts
        inference_budget.py   # reservations, coverage and versioned budget reports
        provider_usage.py     # strict nullable provider-reported counter contract
        validation.py         # strict Pydantic bases and safe configuration errors
        yaml.py               # bounded safe loading, redacted diagnostics
        dates.py              # precision-preserving calendar helpers
        evidence.py           # exact source quotes, spans and derived span hints
        hashing.py            # canonical JSON hashing
        json.py               # strict untrusted JSON decoding callbacks
    evaluation/
        service.py            # offline synthetic benchmark and recovery evaluation
    workflows/
        profile.py            # full-profile validation, immutable review preview and save composition
        opportunities.py      # current profile/filter binding and safe explicit links
        extraction.py         # explicit source-only cache orchestration
        extraction_replay.py  # read-only reference/fixture snapshot and safe audit report
        quote_extraction.py   # source/limit snapshot and single-read ID fixture experiment
        quote_extraction_local.py # local ID inference with a fresh mandatory budget gate
        matching_cache.py     # opt-in private draft cache after consent/input gates
        budgets.py            # configured single-invocation persistent budget gates
```

`shared` imports no domain or infrastructure packages. Configuration depends on shared helpers. Collection depends on configuration and its own contracts; it cannot invoke analysis, storage or inference. Deterministic analysis uses configuration, shared types and posting contracts, without importing CLI, persistence or provider adapters. Extraction depends only on the provider protocol. Matching proposals explicitly orchestrate fixture/Ollama adapters; they remain separate from reviewed scoring. Persistence uses posting contracts and deterministic filtering. Providers do not import analyses; only the Ollama adapter imports the optional SDK. CLI and evaluation compose these services. Offline architecture tests enforce these internal import boundaries and SDK isolation.

The console entry point, `python -m career_intelligence`, arguments, serialized schemas and hash contracts remain stable. Internal Python modules have moved: contributors must use the paths above (for example `career_intelligence.persistence.sqlite` and `career_intelligence.analysis.matching.service`). Old flat imports are not compatibility aliases. Package initializers are passive apart from the small CLI entry-point export. Add packages when used; do not create directories for planned phases.

The optional UI imports only its own adapter, validated config/shared contracts
and the opportunity application service. Only `ui/dashboard.py` imports Streamlit;
the guarded launcher imports no optional framework and remains usable for help in
the base install. `persistence/opportunities.py` reuses SQLite read-only schema/
engine helpers without Store/migrations/recovery, binds one snapshot for counters,
list, detail and source health, and caps page/source/description/VM work. Ordinary
services validate current filter bindings and explicit HTTPS links. Untrusted
posting text uses plain-text widgets; no model/cache/collection or writer is
invoked. AppTest, import-boundary tests and installed-wheel checks enforce these
boundaries; no domain schema or legacy hash changes. See [P1](docs/DASHBOARD.md).

## 3. Boundary contracts

### Configuration

Separate candidate facts and preferences from source and runtime settings. Validate types, nonnegative limits, supported providers, date precision, unique source keys, and URLs before collection begins. Resolve relative paths against the settings file directory. Reject unknown configuration keys to catch typos. Never interpolate secrets into logged configuration.

Implemented in 1.1: a bounded safe YAML loader rejects aliases, duplicate/non-string keys and custom tags; Pydantic validates settings, linked profile and watchlist files. ISO date text retains year/month/day precision. CLI diagnostics omit input values and raw YAML. Validation performs no network calls or database creation. The build uses `uv_build` with a pinned uv toolchain and hashed dependency lock; Python 3.12 is the initially tested compatibility range.

Source entries contain `company_key`, display name, provider, board token, enabled flag, and optional verified official careers URL. Preserve the requested company groups in the initial watchlist, but do not guess board tokens or claim every company uses Greenhouse. Discovery beyond the watchlist becomes a separate authorized connector in a later phase.

### Connector

Use a Python protocol conceptually equivalent to:

```text
collect(source, limits) -> CollectionSnapshot
CollectionSnapshot:
    source_key, scope_key, started_at, completed_at
    records, expected_total, observed_total
    status: complete | partial | failed
    completeness_evidence, errors
```

The connector handles transport and source-specific decoding. Normalization maps source data to domain schemas. A fixture connector returns the same snapshot contract offline. Each board is a failure boundary: a failed board must not roll back another board's committed result.

One reusable HTTP policy supplies explicit timeouts, request limits, response-size limits, conservative per-host pacing, and bounded retries with jitter. Proposed defaults: 5-second connect timeout, 20-second read timeout, three total attempts, one concurrent request per host, a 10 MiB response limit, 60-second maximum retry wait, and a 5-minute run deadline. All are configurable and unvalidated against real board sizes. Honor `Retry-After`; if it exceeds remaining limits, defer the source instead of retrying early. Retry transport failures, 429, and selected 5xx responses; treat other 4xx responses as source failures. Test time and backoff with injected clocks and sleepers.

Where an API supports pagination, exhaust its documented mechanism within the limits and validate completion. Exceeding page, item, time, or response limits makes a snapshot partial. Invalid required records also make it partial. Valid positive observations may still be saved; partial snapshots never supply negative evidence of removal.

### Initial API choice and validation

Propose Greenhouse's public Job Board API. Its documented list route is `GET https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs?content=true`; GET requests need no authentication. The list includes post `id`, `internal_job_id`, `absolute_url`, and `updated_at`; the two IDs represent different identities. Rate limiting is possible. The documented list response includes `jobs` and `meta.total`, without a documented pagination parameter. Verify count consistency and actual board behavior rather than borrowing Harvest pagination. [Official Greenhouse contract](https://docs.greenhouse.io/job-board.html).

The connector issues one list GET per attempt against the documented API host and processes boards sequentially. It compares `meta.total` to the number of returned rows before filtering prospect posts. Missing totals, duplicate post IDs, invalid rows and item truncation produce partial snapshots. An unreadable or oversized body produces a failed snapshot. A valid empty response can be transport-complete. Reconciliation will still need to treat unexpected empty results as anomalies in milestone 1.4.

On 2026-11-25, a single unauthenticated GET for Datadog's public Greenhouse board returned 391 of 391 rows, all normalized successfully. The public board resolves to the employer's careers site. The smoke check used only the documented GET endpoint, retained aggregate counts, and left Datadog disabled in the shipped watchlist. Employer site terms limit content reuse. Review the relevant terms and intended use before enabling recurring collection or retaining and redistributing employer content. Empty-board behavior was tested with a synthetic fixture. Regional hosts remain outside the tested scope. [Datadog careers](https://careers.datadoghq.com/), [public board](https://job-boards.greenhouse.io/datadog), [Datadog site terms](https://www.datadoghq.com/legal/terms/).

### Normalized posting

The 2026-11-30 [real-source pilot](docs/REAL-SOURCE-PILOT.md) verified the Anthropic
token from official careers links and one bounded public API collection: 630/630
rows normalized and persisted, exact replay created zero additional events, and
backup/restore matched. All shipped sources stay disabled. Windows CP1252 exposed
an output error after persistence; model-based CLI JSON now uses lossless ASCII
escaping, consistent with other JSON commands. Schemas, source text and hashes
remain unchanged. Two source-only local extraction attempts were rejected, with
no cache or approved interpretation; broader model quality and human review
remain pending. This does not extend the synthetic live-smoke script or authorize
recurring access, private-profile sharing or new infrastructure.

Pydantic defines one extensible public schema. Required identity comes from the adapter; other fields remain null when unavailable. Empty lists mean an explicitly empty set, while null means unreported. A date with unknown time keeps its precision; use UTC for internal observation timestamps.

| Group | Fields |
| --- | --- |
| Identity | internal job ID, company key/name, source provider, source board/scope, source post ID, canonical URL, source URL, official application URL |
| Role | title, location text and optional structured locations, remote policy, employment type, seniority |
| Timing | publication date, source update timestamp, first seen, last seen, application deadline, expected start date |
| Content | description text, responsibilities, required and preferred qualifications, required experience, technical skills, academic requirements, language requirements, work authorization |
| Compensation | salary range, currency, pay period, compensation type, optional components, provenance, source reference/date, confidence |
| Lifecycle | source-observation status, current revision ID, fingerprint and normalization version |

Keep source HTML/raw JSON separately with acquisition time and payload hash. Derive plain text using bounded decoding and HTML parsing; preserve paragraph boundaries and do not render active HTML. Source fields map directly where supported; Phase 1 leaves description-derived structured facts unknown unless an explicit, tested source mapping exists. Do not equate `updated_at`, publication date, and first-seen time. Map an official application URL only from attributable source data.

Every interpreted fact later adds evidence: revision ID, source field or exact description span, extraction method, and confidence. Candidate facts similarly reference profile fields. A structured extraction cannot silently overwrite source facts.

## 4. Persistence, identity, and changes

Milestone 1.3 uses SQLAlchemy Core tables in `persistence/sqlite.py`. Initial schema version 1 is created transactionally on an empty database. Source snapshots and raw evidence are retained with a content key for replay detection. A cross-platform OS file lock spans the persistent collection operation. Reads use SQLite's read-only mode. Unexpectedly interrupted collection runs are marked on the next writer startup.

Implemented tables cover collection runs, source outcomes, jobs, source aliases, immutable revisions and reviewable identity collisions. Migration 2 adds change events, source presence and reconciliation scope state. Filter decisions follow in milestone 1.5. Stored timestamps use UTC ISO text. A deterministic versioned SHA-256 fingerprint excludes observation metadata and source identity, preserves meaningful content, and sorts explicitly unordered requirement lists.

Start with these tables, with schema versioning from the first migration:

| Table | Purpose and important constraint |
| --- | --- |
| `collection_runs` | Start/end, configuration version/hash, status, counts, timing |
| `source_runs` | Board/scope result, completeness, errors, counts; belongs to a collection run |
| `jobs` | Stable internal UUID, company, latest revision, first/last seen, lifecycle observation |
| `source_postings` | Alias to a job; unique `(provider, board_scope, source_post_id)`, canonical URL, source-specific presence history |
| `job_revisions` | Immutable normalized payload and raw evidence; unique `(job_id, revision_number)` |
| `change_events` | Ordered transitions with changed field paths; unique deterministic event key |
| `filter_decisions` | Job revision, profile/filter configuration version, keep/review/exclude, evidence and reason codes |
| `schema_version` | Ordered schema upgrades, with refusal of newer unsupported schemas |

Small numbered SQLAlchemy migration functions are sufficient initially. Once persisted schemas evolve beyond simple additions, review a migration framework rather than growing an ad hoc one. Do not rely on `create_all` to upgrade an existing database.

Use a transaction per source ingestion: observations, revisions, events, and successful reconciliation commit together. An interrupted transaction must be safe to replay. Persist failure outcomes in a separate transaction after rollback. Refuse concurrent writers using a tested run lock; a second process fails clearly without changing data. Configure foreign keys and transaction behavior explicitly. SQLite driver transaction behavior needs care and integration tests, as described in the [SQLAlchemy SQLite documentation](https://docs.sqlalchemy.org/en/20/dialects/sqlite.html). SQLAlchemy provides a future database seam, not a promise of effortless PostgreSQL migration.

Identity rules, in order:

1. Match the exact provider, board/scope, and source post ID.
2. With consistent company identity, an exact canonical posting URL can attach another source alias. If identity evidence conflicts, keep separate records and record a reviewable collision.
3. A content fingerprint can identify identical revisions and flag duplicate candidates; **content similarity alone never merges distinct vacancies**.

URL canonicalization lowercases scheme/host, removes fragments and explicitly recognized tracking parameters, and preserves identifying query parameters such as `gh_jid`. Do not follow arbitrary links or remove all query strings.

Fingerprint versioned, canonical JSON of meaningful normalized fields using SHA-256. Include title, locations, description, eligibility, dates, and compensation when present; exclude collection timestamps, ordering noise, and provider update timestamps alone. Sort only semantically unordered collections. Preserve meaningful text and numerical changes. On A -> B -> A content changes, create a new revision for each transition; historical content hashes are not globally unique revision identifiers.

### Lifecycle rules

Milestone 1.4 persists these transitions in the source transaction. Event uniqueness and snapshot replay detection prevent repeated delivery candidates. Scope state is keyed by source key and provider scope. Policy changes reset omission evidence. A later distinct complete poll with identical IDs confirms an empty/depleted snapshot, after which normal absence counting applies. Partial/failed polls also clear anomaly confirmation. Availability is aggregated over source aliases, while historical payloads remain immutable. Migration from schema 1 preserves data and establishes presence on subsequent observations.

- First observation: `new` event; say **newly discovered**, not necessarily newly published.
- Meaningful fingerprint change: new revision and `updated` event containing field differences. Unchanged polls only refresh last-seen observations.
- One complete, matching-scope snapshot omits a posting: `missing` observation; keep history and show availability uncertainty.
- Proposed conservative removal policy: two consecutive complete omissions spanning at least 24 hours produce `removed_from_source`. Partial/failed runs do not advance or satisfy this rule; they break the consecutive-omission streak. An empty or unexpectedly depleted board requires an additional independent validation before it can contribute removal evidence. The anomaly threshold is configurable and must be calibrated.
- `removed_from_source` is an observed source condition, not a claim that the employer filled or closed the vacancy. An explicit attributable closing status or unambiguous expired deadline is stored separately with its evidence.
- Reappearance after removal produces `reopened`; return after a single missing observation produces `returned`. Keep the same identity and emit a transition even if the content is unchanged.
- Disabling/removing a source, changing its scope, a timeout, a 404 board, malformed data, or reaching a budget limit never closes jobs.
- A job linked to multiple sources stays available if any source confirms it present. Removal from one alias must not remove the entire opportunity.

Event keys include stable job/source identity, transition/revision sequence, and event type. Replay cannot recreate the same committed transition. Later notifications use a transactional outbox keyed by event, candidate, channel, and delivery kind; external delivery is at-least-once with deduplication, not an unsupported exactly-once guarantee.

## 5. Deterministic filtering

Milestone 1.5 implements pure rule evaluation in `filtering.py` and persists results separately in the migration 3 `filter_decisions` table. Its key contains job ID, immutable revision number and a hash of the profile, filter policy and evaluator version. Refiltering changes decision records without altering source observations, job revisions or change events.

Role/location matching uses word sequences, configured alias groups and exact evidence spans. Unknown or ambiguous facts route to review. Configured title seniorities and attributable comparable annual total compensation can exclude. Comprehensive eligibility interpretation stays in Phase 2. Listing joins decisions for the current configuration, applies decision selection before pagination and orders known locations by profile preference. Table rendering removes control characters from external content.

Return `keep`, `review`, or `exclude`, with reason codes, matched text, and configuration version. These are discovery decisions, not full eligibility assessments or hiring probabilities.

Use configured role aliases for the target AI/ML, software, infrastructure, applied research, and quantitative roles. Explicit incompatible seniority in the title can exclude; absence of a junior label must not. Favor known preferred locations using aliases without inventing remote work authorization. Unknown or ambiguous role, location, experience, and seniority route to review. The optional pay filter applies only to explicitly comparable disclosed annual total compensation; base salary alone cannot establish that total compensation is too low. No currency conversion without a dated authorized FX source. Default uncertain and undisclosed compensation to review/retain.

Phase 1 does not parse every eligibility requirement from prose. It will expose the description and leave those assessments pending Phase 2. Filter changes invalidate only decisions, not job revisions.

## 6. Later intelligent workflow

Implemented in 2.1a: `analysis/extraction.py` defines the quoted-fact schema and validation service, using the protocol in `providers/contracts.py` and bounded replay in `providers/fixture.py`. `jobs extract` selects an immutable revision read-only and returns a separate versioned result; it does not mutate or persist source facts. Only title, location and description enter the provider request. Exact Unicode spans, finite confidence values, collection bounds and explicit-empty evidence are validated. Oversized, malformed, timed-out or unsupported responses produce safe failure statuses, with no retries. This validates textual presence, not semantic entailment. See [the extraction contract](docs/EXTRACTION.md). No database migration or dependency addition is needed for this increment.

The local smoke-validation increment adds prompt v2 with bounded, deterministic span hints derived from those same source fields. This helps a model select exact positions while preserving the original evidence validator: no approximate matches or offset repairs are accepted. Hints and original fields share the configured input-byte budget. The explicit `scripts/smoke_ollama.py --live` path uses a fixed synthetic fixture, disposable SQLite and one bounded provider attempt; its summary contains only checks and safe HTTP timing diagnostics. It never loads a private settings/profile file or existing database. Default tests use mock providers for that script and CI does not invoke inference.

Implemented in 2.1b: a lazily imported LangChain/Ollama adapter, explicitly selected with `--ollama`, uses only a validated loopback IP endpoint. A bounded `/api/show` preflight must identify a local completion model before `/api/chat` receives posting text. Native schema steering preserves raw JSON for the existing validator; tool calls and incomplete generation are refused. HTTP response bytes, timeout, output tokens and context are bounded/configured, with no retries, proxy inheritance, redirects or tracing. A clean task context isolates ambient callbacks; inherited authorization is stripped. SDK clients close on success, failure and cancellation. The pinned integration's private client references are a small documented compatibility boundary. Default installation and deterministic services do not import LangChain. Model/hardware compatibility and semantic extraction quality require a separately authorized live check.

Optional OpenAI remains planned. Local inference needs no OpenAI key. No tools are exposed to a model processing job descriptions. Output can only contribute validated quoted interpretations; it cannot access secrets, execute code, or modify candidate facts. A source quote proves textual presence, not semantic correctness or prompt-injection resistance.

Implemented in 2.2a: `analysis/eligibility.py` evaluates bounded, typed requirements supplied through a local review document. Review provenance, job ID/revision/fingerprint, profile hash and exact source evidence are required; model extraction output cannot be used directly as a review. `jobs eligibility --template` emits an unreviewed skeleton and evaluation requires an explicit as-of date. Calendar bounds, merged experience intervals, explicit apprenticeship policy, literal degrees/proficiency scales, declared authorization and separately attested feasible locations produce rule-level outcomes. Missing or unmapped facts remain unknown. Confirmed mandatory contradictions can produce scoped `not_eligible`; preferred gaps remain potential. Eligibility never mutates source/filter/application state. Output includes review/assessment hashes and unassessed rule families. See [the eligibility guide](docs/ELIGIBILITY.md).

Implemented in 2.2b: review schema 2 supports `all_of` and `any_of` trees, limited to four levels, 32 children per group and 128 total nodes. Every node has source evidence; all branches are validated even when another alternative passes. Four-valued logic propagates met/potential/unknown/contradiction before applying top-level modality and coverage. Nested preferred flags are refused. Flat v1 reviews remain accepted; output/evaluator version 2 exposes nested branch results and leaf coverage.

Education and employment add explicit nullable status/date/evidence fields. No status is inferred from a forecast or missing end. Definite ongoing credit stops at its attestation, and completion is assessed from dated facts. Bound degree windows and completion are evaluated per education entry to prevent combining different qualifications. A shared canonical profile hash view omits only newly added unknown fields, preserving old bindings until known facts are configured. Profile serialization retains nulls. No database migration or new dependency is needed.

These are user-attested facts, not independent software verification. Completeness assertions and feasible locations remain reviewed local configuration bound to the profile snapshot. There is no immigration-law inference, automatic semantic normalization or global hiring-eligibility guarantee. General cross-condition bindings beyond the bound degree rule and automatic equivalence inference remain planned. Exact LLM quotations must not become confirmed requirements automatically. See [the schema-2 guide](docs/ELIGIBILITY-V2.md).

Implemented in 2.2c: review schema 3 adds at most 64 explicit education-index/accepted-label equivalence decisions per degree rule, with rationale and bounded evidence references. Mappings are bound to the existing job/revision/profile review; they do not transfer between rules or imply completion, dates, hierarchy or authority recognition. Any literal or positively reviewed alternative can match; a nonmatching qualification contradicts only after every accepted label has an explicit negative decision. Other paths remain unknown, and hard rejection still needs complete education coverage. All mapping references are validated even in unused branches. Profile reordering invalidates the review hash binding. Output/evaluator version 3 exposes per-qualification match provenance; schema-1/2 reviews remain accepted without mappings. No dependency, database migration, model call or file/URL lookup is introduced. See [the degree-equivalence contract](docs/DEGREE-EQUIVALENCES.md).

Implemented in 2.3a: `analysis/matching/service.py` defines nine explicit dimensions (technical skills, professional experience, academics, seniority, domain, location, compensation, career objectives and entrepreneurial learning). `jobs match` reads a locally reviewed assessment bound to an immutable job revision, profile and full policy hash. Policy files define all weights, five anchors per dimension and confidence/coverage thresholds. Source quotes and known scalar/explicit-empty profile references are validated in every assessment, including excluded dimensions. Notes preserve null versus empty collections. No LLM rating, persistence or state mutation is introduced; exact quotations/references establish presence rather than semantic correctness or reviewer authenticity.

The reviewed levels 0–4 map to 0–100 and ordinary deterministic code computes `sum(weight * dimension_score) / sum(weight)` over dimensions with positive weight and sufficient declared confidence. Coverage is their weight divided by all configured weight. Missing dimensions stay null; an overall score is withheld below minimum coverage or with no included weight. Standard-library rational arithmetic avoids rounding-dependent gates; output rounding occurs afterward. Weighted confidence remains an uncalibrated reviewer declaration. The linear rubric scale and synthetic example weights are conventions, not measured quality. Separate versioned contracts/hashes permit later provider or cache integration without treating model output as a trusted review. See [the matching contract](docs/MATCHING.md).

Implemented in 2.3b: `matching_proposals.py` defines a versioned response schema and constructs a prompt/request only in memory using selected posting fields, bounded source hints, the validated profile and rubric definitions. Its replay API accepts a local path rather than a provider endpoint. Independent `matching_proposals` settings bound the full serialized input (including system/schema/options), response bytes and one cooperative attempt, without retries or profile transmission. Strict JSON and the shared dimension-evidence validator reject an entire unsupported response. Output binds job/revision/profile/policy, input/response hashes and prompt version, and exposes only an unreviewed draft with null reviewer metadata. No aggregate score or approval is generated. Both draft and envelope are rejected by the reviewed matching boundary. Retain the envelope locally for provenance; it is not embedded in a later manually reviewed assessment. See [the proposal contract](docs/MATCHING-PROPOSALS.md).

Implemented in 2.3c: `jobs match --ollama` requires an explicitly configured local model, `matching_local.share_profile: true` and at most 128 unique scalar/null/explicit-empty profile paths. Default sharing is false. The service resolves that selection before any request and supplies only a flat `profile_facts` projection; returned references to unshared fields invalidate the whole proposal. Profile, policy and selected source are snapshotted across asynchronous generation. The existing pinned provider supplies loopback origin validation, local-model preflight, no tracing/credentials/proxies/redirects/retries, HTTP limits and client cleanup. No new dependency or provider transport is introduced. This is consent for the configured local service, not proof that a malicious daemon cannot forward data; the operator must trust/configure it.

Proposal envelope version 2 records the configured model tag, selected paths, provider attempts and a hash of model/sharing/budget settings. Prompt v2 describes the projected fields; response schema and reviewed scoring stay at version 1. Input hashing covers the request contract; provider options are bound separately. No score or approved review is generated automatically. Base wheel checks verify the disabled-sharing gate without importing the optional SDK, while extra tests use the real pinned implementation with synthetic profiles and mock HTTP. No live matching call or private-profile transmission was performed for this increment. See [the local matching guide](docs/LOCAL-MATCHING.md).

Implemented in 2.3d: `analysis/matching/ranking.py` is a deterministic service over selected typed reviews and current source revisions. `jobs rank` loads at most 64 bounded review files, and storage selects the latest revisions together in one read-only query (unknown jobs are omitted). Each valid review is reassessed through the existing matching service, with the same profile/policy/revision binding and evidence validation. All documents for duplicated job IDs are rejected; stale, malformed or unsupported inputs produce safe indexed issues while valid inputs remain usable. No state, dependency or schema migration changes.

Scored assessments are compared only when their positive-weight/sufficient-confidence included dimension sets match exactly. There is no global rank across groups. Valid insufficient-coverage assessments stay visible without a rank. Published six-decimal scores sort descending, with competition ties and job-ID display order; hidden precision or reviewer confidence does not break ties. Coverage gating still occurs before rounding in matching. A versioned ranking hash covers reports, indices and provenance. Source availability, eligibility and application state remain separate. See [the ranking contract](docs/RANKING.md).

Independently validated automatic semantic assessment and measured matching quality remain planned. Fixture/mock transport success establishes structural/textual compatibility only. Scores measure configured fit, not hiring probability. Eligibility and deadlines may later change recommendation priority independently of fit.

Implemented in 2.4a: `analysis/compensation/service.py` and read-only `jobs compensation` keep employer-disclosed base, bonus, equity, signing bonus, total compensation and other amounts separate from external benchmarks and estimates. Source-bound local reviews need exact posting evidence for every employer component and payment-count parameter. External records require publisher/reference/evidence or method/assumptions/evidence; no reference is fetched or independently verified. All records retain optional currency/unit/period/tax/guarantee/date/confidence metadata, with decimal strings and null/empty distinctions.

Annual normalization uses isolated exact Decimal arithmetic, only for known monetary employer amounts/currency and an annual period or explicit source-backed annual payment count. One-time/signing amounts, percentages, share counts and unresolved equity valuation/vesting do not become annual cash. No 12/13 months, hours, weeks, FX, tax, price or guaranteed payout is assumed. Original values and normalization basis remain distinct. Components and stated totals are never summed; external context cannot replace employer disclosure. Profiles, filtering, matching and rankings are unchanged. This adds no dependency, migration, model or external service. Automatic interpretation, package reconciliation and authorized market/FX integrations remain planned. See [the compensation contract](docs/COMPENSATION.md).

Implemented in 2.4b: `analysis/compensation/comparison.py` recalculates the source-only assessment, then aligns each explicit employer total separately with the current profile's target and fallback. An explicitly selected versioned policy defines tax basis and total certainty; null/unknown or mismatched basis/currency/annualization prevents comparison. Known interval bounds produce meets/below/overlaps, open bounds can remain uncertain, and missing goals stay unknown. No fallback silently substitutes for a target, no base/context replaces total pay, and multiple totals require review instead of favorable selection. Results bind full profile/policy hashes while the underlying source-pay assessment remains unchanged. Existing profile/config hash contracts and source/filter/matching/ranking state are untouched. This is conditional alignment of reviewed disclosures, not a guaranteed payout or eligibility/filter decision. See [the comparison contract](docs/COMPENSATION-COMPARISON.md).

Phase 3 wraps application services in LangGraph with branches for unchanged revisions, excluded postings, explicit ineligibility, unavailable models, exhausted budgets, and relevant preparation candidates. LangGraph supplies explicit state/control flow; it is intentionally deferred until these branches exist. [LangGraph overview](https://docs.langchain.com/oss/python/langgraph/overview).

Cache analysis by job revision, candidate fact/preference hash, model, prompt, schema, and rubric versions. Profile/model changes may deliberately reanalyze existing jobs; routine collection only schedules new or materially changed jobs. Enforce call/token/run budgets before each model call; record actual usage and price provenance, leaving cost unknown when rates are unavailable. LLM failure preserves deterministic discovery and reporting.

Preparation covers likely topics, algorithms and referenced exercises, statistics, ML/system design, software engineering, role domain, behavioral practice, candidate projects/CV suggestions, and feasible 2/5/10/20-hour plans. Mark company-specific claims as confirmed only with cited evidence; otherwise label general recommendations. Feedback can personalize future plans, but never promotes practiced skills into verified profile facts automatically.

The historical Phase 4 backlog adds interchangeable notification providers and
scheduling. Selected Phase 5 interface/tracking work is now advanced through
product milestones P1–P4, separate from source availability. P1 uses the approved
optional Streamlit adapter. Phase 6 evaluates the
hybrid system against the deterministic baseline; authenticated shared use has
its own isolation/privacy/operations gate. See the [delivery sequence](docs/PRODUCT-PLAN.md).

## 7. Trade-offs and deployment assumptions

P2 introduces private profile-file persistence, separate from immutable source SQL
records and caches. The optional profile adapter calls `workflows.profile`; only
dashboard/profile UI modules import Streamlit. Bounded file snapshots reuse the
same safe loader through `model_from_bytes`, preserving legacy file validation.
The initializer publishes a new private config/profile directory; later saves
replace only the configured private profile after preview, strict confirmation,
context/version checks and an OS lock. UI drafts are private per-session transient
data, never a global profile or an authorization/persistence mechanism.

Explicit refilter takes profile then database locks, checks the current schema
without Store entry/migration/recovery, and reuses the existing deterministic
transaction. It is separate from saving and preserves source/cache/budget state.
No analysis approval or private inference is introduced; hashes detect context
changes, not authenticated identity. See [the P2 boundary](docs/PROFILE-EDITOR.md).

P1b's description presentation reuses the unchanged normalization primitive moved
to `shared/html.py`, with the existing Greenhouse private import alias preserved.
`shared/description.py` binds selected revision markup to canonical text, builds
bounded heading/list/emphasis blocks and emits fixed Markdown over fully escaped
source fragments; unsupported structures fall back whole to stored plain text.
Only bounded Greenhouse content is selected, then stripped from application results.
The optional adapter keeps HTML rendering disabled and exposes the original text.
`shared/search.py` provides deterministic word matching (case/accent normalization,
all terms/free order, technical suffixes); the legacy phrase query default remains.
No source/schema/hash/cache/provider contract changes or semantic search are added.
See [the presentation/search contract](docs/READABILITY-SEARCH.md).

The quote-ID experiment separates a new wire schema/prompt from the existing
native extraction contract. A source-bound catalog assigns IDs to exact bounded
passages; the wire reply selects IDs and code resolves them, without repairing
model-supplied text/offsets. All catalog entries are checked, stale/unknown IDs
reject whole replies, and null/explicit-empty distinctions remain. A separate CLI
has only catalog export and fixture replay; no inference/cache/budget path exists.
Resolved facts retain null confidence/reviewer/date and mandatory review, with
catalog/request/wire/resolved-schema/byte/runtime provenance. This tests structural
referencing, not semantics or model compatibility. Legacy prompts, native/response/
cache/reference contracts and dependencies are unchanged. See
[the experimental contract](docs/QUOTE-EXTRACTION.md).

The separate local quote-ID workflow composes the same catalog/request/resolver
with the existing Ollama adapter and a fresh mandatory persistent budget gate.
Its narrow import-boundary exception permits `workflows.budgets` reuse without
moving domain logic or optional SDK imports. Input/empty-catalog checks precede
writers; reservation precedes SDK/preflight and no lock spans inference. Returned
wire rejection retains the existing charged `returned` budget state, with raw
provider counters distinct from bounded text hashes. Only budget writes/additive
migrations are allowed, without collection recovery or cache changes. Reports bind
private snapshots/settings/runtime, retain unknown model identity and require
review. No new dependency, provider default or native/fixture contract changes.
SDK/HTTP tests are mocked; a live model trial remains separate. See
[the local integration guide](docs/LOCAL-QUOTE-EXTRACTION.md).

Offline reference replay composes the existing strict extraction validator with a
separate single-use fixture snapshot adapter and pure evidence comparator. Reference
and current input checks precede fixture reads; revision/reference/limits snapshots
are private across awaits. Reports bind actual bytes, current request/limits and
comparison/runtime versions, while explicitly declining historical generation
provenance. Unknown/pending references do not yield agreement; exact multiset quote
differences ignore ordering/confidence without judging semantics or producing a
score. No source/cache/budget writes or new inference/dependency occurs, and legacy
fixture/native/cache/prompt contracts retain their behavior. See
[the replay guide](docs/EXTRACTION-REPLAY.md).

Source-reference preparation adds `analysis/extraction_review.py` and a small
CLI composition module. Schema-1 documents bind the exact source/native schema
and retain unknown fields plus explicit annotation provenance. All passages/facts
are checked before reporting pending or declared review; declarations never
authenticate a human or prove semantics. References are independent of candidate,
prompt/model and hint settings, and do not feed scoring or analysis automatically.
The command reads one revision without writers, migrations, providers, caches or
budget changes. No benchmark metrics, dependency or infrastructure is introduced.
See [the reference preparation guide](docs/EXTRACTION-REVIEW.md).

Extraction prompt v3 uses a separate shared source-passage selector: bounded
sentence/line units are sampled across the description with at most one title and
one location context passage. Two streaming passes keep candidate storage bounded;
the selector adds no semantic categorization, source rewrite or provider behavior.
Original fields, strict evidence validation and byte budgets remain authoritative.
The legacy token helper stays in use for matching, preserving its prompt/input and
private-cache contracts. Native extraction schema and result/outer/database
versions stay unchanged; the new prompt, input and bound result schema invalidate
prior extraction keys without deleting old rows or triggering inference. See
[the passage-selection contract](docs/EXTRACTION-PASSAGES.md).

The extraction-diagnostic increment adds a fixed-code provider-error reason and
schema-2 extraction result with a nullable schema-1 diagnostic. Only known reasons
and top-level extraction field names are exposed; unknown metadata/exception text
are never echoed. Completion, JSON, response shape and source evidence retain
separate validation boundaries and whole-response rejection. The native model
response schema/prompt and matching outputs remain unchanged. Existing extraction
cache keys invalidate through full result-schema binding, without migration or
automatic refresh. A new explicit trial window on a copied database tested a
larger output cap while preserving initial charges and source data; both responses
failed evidence validation. See [the diagnostics and trial record](docs/EXTRACTION-DIAGNOSTICS.md).

Increment 2.5f adds `cache prune-matching` as an explicitly selected private-table
operation. Both retention entry points use the same bounded metadata/transaction
implementation with internal fixed table selection. No SQL identifier comes from
content or CLI arguments. The extraction report stays unchanged; private reports
add `cache_kind: matching_proposals`. Preview/apply, exclusive cutoff, strict
metadata checks, fresh selection and keyset continuation retain their semantics.
The private path reads only keys/timestamps and changes only matching-cache rows;
source data, extraction cache, running collection state and quota/usage remain
intact. Schema 7 is unchanged; older schemas without that table remain empty/read-only
for this operation. No recovery/migration, inference, refund or physical-erasure
claim is introduced. See [the private-retention contract](docs/MATCHING-RETENTION.md).

Increment 2.5e adds a separate opt-in cache for potentially private matching
proposals. A small workflow wraps the provider protocol; the matching service
accepts a provider decorator and still imports no persistence/workflow package.
Lookup runs inside generation, after current consent/allowlist/input gates and
outside budget reservation on hits. Keys bind full profile/policy snapshots,
request/result schemas, prompt, runtime, limits and fixture bytes or declared
model digest plus local sharing/provider settings. Every hit re-enters the existing
validator; only complete grounded drafts are stored, never approval or scores.
Schema 7 adds a separate revision-bound table, preserving read-only schemas
3/4/5/6 and collection state during cache-only writes. Transactions retain the
first concurrent success unless explicitly refreshed, with no writer lock during
inference. Hits neither reserve quota nor replay telemetry. Existing extraction
pruning leaves this private table intact. See [the private-cache contract](docs/MATCHING-CACHE.md).

Increment 2.5d adds explicit derived-cache retention with a separate CLI module,
shared request/report contracts and a small persistence service. Default preview
uses a read-only transaction. Apply mode uses the existing writer lock and one
transaction for current selection, validation and deletion, without `Store`
recovery/migration. Keyset pagination scans at most 1,000 entries plus lookahead;
only bounded keys and timestamps are fetched. Full source records, collection
state, quota reservations and telemetry are untouched. Errors roll back the batch,
and pruning never invokes inference or refunds quota. No scheduled cleanup,
physical-erasure promise, new schema/index/dependency or ledger pruning is added.
See [the retention contract](docs/CACHE-RETENTION.md).

Increment 2.5c adds a typed `ProviderResponse(text, usage)` metadata channel while
retaining plain-string fixture/mock providers. The Ollama adapter captures bounded
raw final-response counters before SDK coercion; strict nullable values, protocol
status, API provenance and a response hash remain separate from generated facts.
Per-invocation capture survives safe errors/cancellation without shared mutable
state or changing the original cancellation type. No extra HTTP request, SDK
dependency or model call is added. Schema 6 persists immutable nullable observations
with terminal reservations and validates their shapes before SQL aggregation.
Legacy schema-5 inspection remains read-only with unknown observations. Budget
execution/inspection envelopes use version 2 with coverage, known subtotals and
full totals only when all reservations have the relevant counter. Cache hits do
not replay telemetry; content acceptance, consent and conservative charges stay
independent. Costs remain null. See [the provider-usage contract](docs/PROVIDER-USAGE.md).

Increment 2.5b composes a provider-neutral reservation wrapper with explicit persistent CLI gates for Ollama extraction/matching. A configured named policy shares conservative call-slot and requested-output-ceiling limits across operations in one database/window. Schema 5 adds immutable window policies and reservation rows; transactions/foreign keys/check constraints and the normal writer lock prevent overdraw. No lock spans provider execution. All reservation states remain charged, including unknown/crashed work, and completion recording never refunds a slot or masks a successful response. Raw requests/profiles/responses and pricing are absent from the ledger; 2.5c adds separate nullable provider observations. Hits, failed input/consent gates, fixtures and deterministic services do not reserve. Source/cache reads retain schemas 3/4/5; budget/cache writes preserve collection-run state. Configured budget mode adds an execution envelope; normal outputs and default unbudgeted behavior remain. New failure statuses extend result schemas and therefore invalidate older extraction cache keys through the existing schema hash. See [the budget contract](docs/INFERENCE-BUDGETS.md); pricing and retention remain separate increments.

Increment 2.5a introduces an opt-in source-only extraction cache and a small application workflow composing the existing validator/provider boundary with SQLite persistence. Schema 4 adds one table with unique request identity and a job-revision foreign key; source queries accept schema 3 read-only, while cache saves or normal collection writers migrate additively. Cache-only writes do not recover collection runs. Successful responses alone are saved, every hit is revalidated, and explicit refresh replaces derived cache data only after success. Keys bind the complete request/result contract, prompt version, source revision, limits, provider settings, runtime versions and fixture bytes or declared local model digest. Inputs are snapshotted and no writer lock spans inference. Concurrent misses may both call the provider; the first committed success wins unless refresh is selected. Corruption fails closed without provider fallback; write failure preserves the extraction with an explicit diagnostic. Source/profile/filter state remains separate. Cache evaluator version must change with otherwise unbound behavior changes. Persistent budgets are implemented in 2.5b; caching of private-profile analyses remains planned; see [the cache contract](docs/EXTRACTION-CACHE.md).

Increment 2.4c adds a separate source-only package review bound to the full compensation review and selected revision. Packages reference one disclosed employer total and reviewed non-total members; explicit alternative groups remain disjoint and unselected. Every relationship/empty-member quote and all references are validated, including unannualized records. Individual exact-decimal checks require known identical currency, tax/guarantee basis and reference date; missing normalization/bases/bounds remain not comparable or unknown. No components or totals are summed, and no-conflict results do not prove package consistency. Existing source-pay/goal-comparison contracts and all source/profile/filter/matching state remain unchanged. The CLI exposes mutually exclusive `--packages-template`/`--packages-review` options requiring `--review`; see [the package contract](docs/COMPENSATION-PACKAGES.md).

Milestone 1.6 adds an offline evaluation module and a standalone script using the existing data contracts. Synthetic annotations, the candidate profile and keyword baseline are versioned with measured output. A separate end-to-end integration test controls the HTTP transport and observation clock while exercising normal CLI entry points. Eligibility accuracy and hybrid comparison remain unevaluated until the Phase 2 components and reviewed labels exist.

Backup/restore uses Python's SQLite backup API under the existing writer lock. Integrity and foreign-key checks run before publication to a new destination. A temporary snapshot is atomically published with a hard link on the destination filesystem, requiring hard-link support. This preserves existing output files and avoids exposing partial backups. Recovery and retention procedures are in [docs/OPERATIONS.md](docs/OPERATIONS.md).

After the initial documentation push, develop every increment on a dedicated branch and submit a PR to `main`. Establish CI in milestone 1.1, alongside the first executable code: locked installation, lint/format checks, offline tests across Windows and Linux, and package-build validation. Extend the checks with each milestone. Delivery automation is introduced with Phase 4 deployment packaging once the release target is defined.

| Choice | Benefit | Limitation / revisit trigger |
| --- | --- | --- |
| One synchronous process | Straightforward debugging and transactions | Add bounded parallelism only after measured collection bottlenecks |
| Greenhouse first | One narrow connector to validate end to end | Does not cover the full watchlist; other ATS adapters are explicit later work |
| SQLite and local run lock | No database service or queue | One writer; multi-user or concurrent workers require PostgreSQL design and tests |
| Standard-library CLI and retries | Small dependency surface | Reconsider richer frameworks only after actual CLI/transport needs emerge |
| Persist revisions and raw evidence | Auditable changes and repeatable evaluation | Storage grows; define retention and purge before sustained collection |
| Conservative unknown handling | Lower risk of silently missing opportunities | More review work; benchmark precision/recall before tightening filters |
| Defer agent frameworks | A reproducible baseline before LLM complexity | No semantic fit or personalized preparation in Phase 1 |
| Single-user domain | Deliver a useful personal tool quickly | SaaS still needs auth, tenant isolation, consent, quotas, retention, and operational security |

Phase 1 targets a local Windows PowerShell workflow and Linux CI. No always-on host is assumed. Later scheduled execution needs a persistent disk, source-compatible outbound access, mutually exclusive runs, backups with a restore test, and explicit Europe/Paris scheduling including daylight-saving behavior. Docker does not itself provide persistence or scheduling. Do not select cloud services, paid APIs, SMTP providers, or model hardware before their constraints are known.

Keep runtime databases, raw payloads, logs, private profiles, CVs, credentials, and caches out of Git from the first implementation milestone. Operational logs contain identifiers, reason codes, counts and timings, not full private profiles or job bodies. Model requests receive the minimum necessary candidate information. Define personal-data retention and commercial data-use permissions before productization.
