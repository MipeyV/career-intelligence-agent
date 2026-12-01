# Local opportunities dashboard (P1)

P1 implements a read-only browser view over the existing stored opportunities.
It includes literal Unicode search across title/company/location, exact company
filtering, stored current-profile discovery decisions, conservative source
presence, pagination, a selected detail, explicit official links and source-run
freshness. All counts describe the complete selected query, not the visible page.
Profile/CV editing, manual applications, collection buttons and AI assessments
were later product milestones at P1. P2 now provides opt-in
[private profile/search editing](PROFILE-EDITOR.md), with preview/confirmation and
a separate saved-profile refilter action. CV import, tracking, collection buttons
and AI presentation remain later [product milestones](PRODUCT-PLAN.md).
The [usability guide](DASHBOARD-USABILITY.md) describes the current icon navigation,
profile tabs, light/dark menu and explicit filtered-results journey.
The newer [conversation guide](SEARCH-ASSISTANT.md) describes the current minimal
entry page, default exploration, fixed uncertainty diagnostics and lexical ordering.

## Install and launch

The optional [dependency set](DASHBOARD-DEPENDENCIES.md) was approved on 2026-11-30.
Base CLI and Ollama installations remain independent:

```text
uv sync --locked --dev --extra dashboard
uv run --locked --offline --extra dashboard python -m career_intelligence.ui --config conf/settings.yml
```

Open `http://127.0.0.1:8501`. Use `--port 8507` to choose another local port.
Stop the terminal process with Ctrl+C. `python -m` also avoids this Windows
machine's restriction on generated console `.exe` launchers. Initial installation
downloads the approved packages; subsequent commands use the locked offline cache.

The operator supplies the config path in the terminal. The browser has no file
path selector or upload field. Its read-only role does not create a missing
database: collect a selected fixture or verified source explicitly through the
CLI first. For a synthetic demonstration, create a local settings copy using
absolute profile/watchlist paths and an ignored disposable database, then run:

```text
uv run --locked --offline python -m career_intelligence collect --config conf/demo.local.yml --fixture tests/fixtures/greenhouse/initial.json --persist
uv run --locked --offline python -m career_intelligence jobs refilter --config conf/demo.local.yml
uv run --locked --offline --extra dashboard python -m career_intelligence.ui --config conf/demo.local.yml
```

Using `conf/settings.yml` directly shows whichever database that configuration
selects. It does not silently collect the watchlist or seed demonstration records.

## Reading the interface

- Search now offers **Tous les mots** (dashboard default: all words, free order,
  case/accent insensitive) and **Phrase littérale** (legacy contiguous NFKC/casefold
  substring). Both search title/company/location; neither is semantic/model search.
  Punctuation-only queries remain literal, not wildcards. The company filter still
  matches the whole displayed company name. See [P1b](READABILITY-SEARCH.md).
- The page size is 10, 20 or 50. Changing any search filter/page-size resets the
  page to one. A page beyond the results is empty while the full count stays visible.
- The default **À explorer** view selects current `keep` and `review` decisions. Uncertain,
  excluded and missing/stale decisions remain accessible in their own views, with
  counters for the browsing scope before the selected decision view. Profile edits
  require explicit confirmation and then **Afficher mes offres filtrées**; missing
  current decisions also expose **Actualiser mes résultats** in the offers page.
- The UI orders evaluated matches, native title matches, shared title words and
  known location before the stable observation/job-ID tie order. The API default
  retains recorded observation order. This is exploratory display order, not a
  reviewed matching rank or application recommendation.
- “À explorer”, “À vérifier” and “Écart explicite” are stored deterministic
  discovery decisions. A missing current revision/profile/filter hash is shown as
  “Filtrage absent ou périmé”, with no automatic recomputation. Run `jobs refilter`
  explicitly, or use the gated browser actions above, to refresh those decisions.
  Reviewed eligibility/matching and cached
  proposals are not loaded, approved or displayed as current by this view.
- Presence means last known source observations under the reconciliation policy.
  One listed alias keeps the job listed; all known aliases must have proven removal
  for removal to be displayed. Unknown aliases retain uncertainty. Source failure
  never establishes a job closure, candidate ineligibility or application state.
- The source section shows up to 100 recorded source/scope pairs, their latest
  report/status and most recent complete snapshot. Failed storage may lack the
  original completion date. A non-finished collection run remains visible and is
  never recovered by the browser. Times are stored offsets/UTC, not invented dates.
- “Sources activées” counts the current operator configuration. Historical recorded
  source reports and current activation are different facts. Fixture/live origin
  is not retained as an authoritative per-source flag in the existing database;
  the interface therefore does not label every stored posting as live-verified.

Descriptions retain the 100,000-code-point preview limit and visible truncation.
Supported source headings/lists/bold are now restored only after exact text binding,
with safe generated formatting and the original text available. Unsupported or
mismatched markup retains plain text; no AI summary or importance judgment occurs.
Missing text/location stays unknown. Radio labels are bounded
display previews with Markdown image/link delimiters neutralized; details retain
the exact stored text. Only validated explicit HTTPS application links are offered,
without credentials, whitespace/control characters, backslashes or invalid ports.
Identifying query parameters remain intact. Navigation requires a user click;
no job link is fetched, preflighted or submitted automatically.

## Architecture and operational boundary

`shared/opportunities.py` defines strict bounded query/result contracts.
`persistence/opportunities.py` reuses the established SQLite read-only connection
and schema checks (legacy schemas 3–7), selecting only required fields without raw
records. A single transaction binds list, detail, counters and source health.
Page sizes cap at 50, source reports at 100, query text at 120 characters and scans
at five million SQLite VM instructions. This is an instruction bound, not a
wall-clock latency guarantee. Over-budget or invalid reads fail with safe errors.

`workflows/opportunities.py` binds the operator-loaded profile/filter hash and
validates explicit links. The optional `ui` adapter calls this service directly;
it never runs/parses data CLI commands or imports model SDKs. Opportunity UI state
stores transient pagination/filter widgets; P2 separately keeps private transient
editor drafts until an explicit file save. There is no global profile,
data cache, writer Store, migration, collection recovery, cache/ledger write,
provider invocation or inferred score on page load or rerun.

The launcher forces loopback, headless mode, disabled usage telemetry/file watching/
agent API/static serving, safe error details, disabled external error-help links
and built-in local theme/font. Explicit CLI settings override ambient settings
for those keys. Normal Streamlit server/browser traffic remains local. This is a
trusted single-operator installation; a different browser tab is not an isolated
user. Shared hosting/authentication and owner-scoped storage remain separate gates.

## Verification and limitations

Offline tests use synthetic temporary SQLite and the pinned Streamlit `AppTest`:
pagination/full-scope counts, literal/Unicode search, stale binding, legacy reads,
source failure, multi-source presence, nulls, bounded descriptions, safe links,
launcher guards, reruns/restart and byte-identical database preservation. Installed
wheel checks exercise both the application query and optional actual UI renderer
outside the repository. CI adds Windows/Ubuntu dashboard jobs alongside base and
Ollama variants. Tests never invoke live collection or a model.

The first local dataframe trial failed because Windows application control blocked
a Pandas native DLL. The delivered list/detail view uses built-in text/layout/radio
widgets and does not import Pandas for table rendering. Pandas remains a required
Streamlit transitive; this does not establish that other dataframe/chart features
work under that host policy. The final supported view is checked independently.

Browser checks use ignored `data/dashboard/p1/` configurations: the synthetic
fixture database and the existing 630-post public Anthropic pilot database.
No new public collection, source activation, inference, private-profile sharing
or model download is performed. Original source facts and budgets remain intact.
These demonstrations establish a read-only view, not relevant source coverage,
validated model quality or completion of the personal-release checklist.

Final local verification on 2026-11-30 (Windows/Python 3.12.14) passed 1,365 base
tests (five optional modules skipped), 1,451 Ollama tests (dashboard module skipped)
and 1,367 dashboard tests (four Ollama modules skipped), including 43 added cases.
Ruff lint/format, locked installs, offline source/wheel builds and all three
isolated wheel checks passed. Browser checks at 1440 and 390 CSS pixels observed
no horizontal document overflow; the public search `Research Engineer` returned
36 results, with 20 displayed on page one. Observed browser resources stayed on
loopback. This is a local smoke check, not a comprehensive mobile usability audit.

Final local verification on 2026-11-30 (Windows/Python 3.12.14) passed 1,365 base
tests (five optional modules skipped), 1,451 Ollama tests (dashboard module skipped)
and 1,367 dashboard tests (four Ollama modules skipped), including 43 added cases.
Ruff lint/format, locked installs, offline source/wheel builds and all three
isolated wheel checks passed. Browser checks at 1440 and 390 CSS pixels observed
no horizontal document overflow; the public search `Research Engineer` returned
36 results, with 20 displayed on page one. Observed browser resources stayed on
loopback. This is a local smoke check, not a comprehensive mobile usability audit.
