# Dashboard usability and filtered results

This guide records the earlier usability increment. The later
[conversation/exploration increment](SEARCH-ASSISTANT.md) replaces its emojis,
changes the initial decision view to keep/review exploration, adds a minimal local
conversation and replaces default recorded ordering with explicit UI discovery
ordering. Its historical verification below remains a record of the earlier slice.

This increment improves the existing optional Streamlit application without a new
framework or dependency. The sidebar has icon-labelled navigation, profile facts
use seven tabs instead of nested expandable sections, and short fields use compact
inputs. Lists retain individual entries, order and multiline references. Tabs
intentionally render every form field, so selecting a tab cannot discard a hidden
draft field. No raw HTML, JavaScript or source-driven styling is introduced.

## From profile to results

1. Select **Profil et recherche**, edit the appropriate tabs, then choose
   **Prévisualiser les modifications**.
2. Review the current/proposed values, check the confirmation box and confirm.
   An edited but unconfirmed draft is not an active profile.
3. Choose **Afficher mes offres filtrées**. This explicitly recalculates the saved
   profile's deterministic filters, then opens **Correspondances** at page one.
   Additional browsing search/company/availability restrictions are cleared by
   this action. It never uses an unconfirmed draft or initiates collection/inference.

The offers page also shows an explicit **Actualiser mes résultats** action when
the browsing scope contains missing/stale filter bindings. Recalculation requires
the existing private workspace and launcher `--edit-profile` gate. Merely loading,
searching, switching views/themes/tabs or saving a profile never recalculates.
Failure retains the saved profile and displays a safe error, without navigating
as though the operation succeeded. Existing profile locking, schema/input limits,
transactions and preservation of source/cache/budget/collection state still apply.

## What the views mean

| View | Current discovery decisions included |
| --- | --- |
| Correspondances (default) | `keep` only: evaluated discovery criteria are satisfied |
| À vérifier | `review`: missing or uncertain information, including role/location |
| Sans écart explicite | Union of `keep` and `review` |
| Toutes les offres | All states, including explicit gaps and missing/stale decisions |
| Écarts explicites | `exclude` according to the configured deterministic policy |
| À actualiser | `not_current`: no decision bound to the current revision/profile/policy |

These are selectable views, not deletion or final eligibility decisions. An unknown
requirement, work right, pay or qualification is never relabelled as a confirmed
match or hard rejection by the interface. Zero explicit matches can coexist with
many uncertain opportunities, which remain available under **À vérifier**.

The first counter describes the selected view across all its pages. Other counters
describe the same search/company/source-presence scope before choosing a decision
view. Both sets come from one bounded read-only database snapshot; changing a view
cannot hide the number of uncertain or stale opportunities in that browsing scope.
The query API preserves its previous defaults; `decision="profile"` is an additive
union selector and `scope_decisions` is an additive result field. Filter evaluation,
versions, hashes, source normalization and legacy phrase search remain unchanged.

Discovery evaluates configured title/role aliases, location aliases and title
seniority, plus comparable pay only when that existing policy is enabled. It does
not automatically validate every description against the candidate's dates,
education, experience, objectives or skills. Search remains lexical. This increment
does not add semantic inference, new employers or a live source refresh.

## Light and dark

Open the **⋮** menu at the top right and select **Light**, **Dark** or **System**.
The launcher supplies separate local light/dark palettes and exposes Streamlit's
viewer menu, with developer controls hidden. This uses the pinned framework's
[native theme switching](https://docs.streamlit.io/get-started/fundamentals/additional-features)
and [light/dark configuration](https://docs.streamlit.io/develop/api-reference/configuration/config.toml).
Theme selection is a browser presentation preference, not a profile/config write
or authenticated-user boundary. Loopback, disabled telemetry/file watching/agent
API, safe errors and explicit operator-selected paths remain enforced.

## Verification and limits

On 2026-12-01, offline Windows/Python 3.12.14 checks passed 1,435 base tests,
1,521 with Ollama and 1,446 with dashboard. Eleven new cases cover scope/view
counts, unknown/stale separation and actual confirm/apply/navigation/error flows.
All 11 dashboard/editor AppTests passed again after the final compact layout.
Ruff lint/format, offline source/wheel build and all three isolated wheel checks
passed. The 16-case synthetic evaluator retained zero model calls, zero replayed
events and equal backup/restore state; annotations await independent human review.

A synthetic browser profile on a disposable copy of the public Anthropic pilot
was edited, previewed, confirmed and explicitly applied: 31 explicit matches,
465 uncertain jobs and 134 configured gaps remained distinct among 630 postings.
These are demonstration results, not the user's profile or a quality evaluation.
Light/dark and a 390-pixel viewport were inspected; no document-level horizontal
overflow, browser exception or external resource was observed. Original example
profile/public database hashes were preserved. Personal source coverage, semantic
quality and authenticated multi-user use remain separate future work.
