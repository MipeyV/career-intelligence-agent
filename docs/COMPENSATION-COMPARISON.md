# Compare disclosed totals with candidate goals (2.4b)

`jobs compensation --review ... --compare-policy ...` adds read-only comparison
to [the reviewed compensation workflow](COMPENSATION.md). It recalculates the source
assessment, then compares each explicit employer `total_compensation` component
separately with the current profile's target and fallback goals. No model, FX,
tax conversion, job rejection, matching score or state change is invoked.

## Explicit comparison basis

Currency and goals come only from `preferences.compensation` in the validated
profile. The [synthetic comparison policy](../conf/compensation-comparison.example.yml)
specifies the interpretation basis, without duplicating or overriding those goals:

```yaml
schema_version: 1
policy_version: synthetic-gross-target-v1
tax_basis: gross
total_certainty: target
```

Select a policy explicitly; the example is not a personal recommendation or an
assumption about your goals. `tax_basis` is gross/net/null and `total_certainty` is
guaranteed/variable/target/null. A null policy basis stays unknown, even if the source
also has null. Known values must match exactly: guaranteed and target amounts are
not silently treated as equivalent. Confidence is retained as an uncalibrated review
declaration, not a guarantee about a variable/target payout.

Source amounts must be monetary, annual or normalized with explicit source-backed
payment counts, and use exactly the profile currency. Unknown currency, missing
counts, nonmonetary/one-time values, FX requirements, unknown/incompatible tax basis
or certainty produce `not_comparable` reasons. Nothing supplies a missing total.
Base alone, bonus, equity, benchmarks and estimates cannot replace total compensation.

## Disposable example

Using the ignored settings/database from [the compensation guide](COMPENSATION.md),
persist the [synthetic total-compensation posting](../tests/fixtures/greenhouse/compensation_total.json):

```text
uv run --locked --offline career-intelligence collect --config conf/pay-demo.local.yml --fixture tests/fixtures/greenhouse/compensation_total.json --persist
uv run --locked --offline career-intelligence jobs list --config conf/pay-demo.local.yml
```

Generate a template for that posting, keeping its generated source identity fields.
After actual source review, fill reviewer/date metadata and add this employer
component (an excerpt, not a complete review):

```yaml
id: total
kind: total_compensation
minimum: "90000"
maximum: "110000"
unit: money
currency: EUR
period: annual
tax_basis: gross
certainty: target
source:
  text: "Annual gross target total compensation: EUR 90000 to 110000."
  evidence: {field: description, start: 0, end: 60}
```

Then run, replacing `JOB_ID` and using your ignored reviewed file:

```text
uv run --locked --offline career-intelligence jobs compensation --config conf/pay-demo.local.yml --job-id JOB_ID --review data/pay-demo/total.local.yml --compare-policy conf/compensation-comparison.example.yml
```

With the public synthetic profile's EUR 100000 target, that reviewed range overlaps
the goal. Its fallback is null and therefore `threshold_unknown`. A separately
configured EUR 90000 fallback would be met at the inclusive lower bound. Those
numbers are synthetic examples, not proposed personal compensation requirements.

## Per-goal outcomes

Target and fallback are always reported independently. There is no silent fallback
floor or replacement of a missing target. For a compatible reviewed interval:

| Status | Meaning |
| --- | --- |
| `meets` | Known minimum is at least the goal |
| `below` | Known maximum is strictly below the goal |
| `overlaps` | Both bounds are known and the interval includes the goal and lower values |
| `uncertain` | An open bound prevents those conclusions |
| `not_comparable` | Source amount/unit/annualization/currency/basis is incompatible or unknown |
| `threshold_unknown` | This goal is absent from the profile |

An unknown minimum is never filled with zero; an unknown maximum is never invented.
Comparison uses exact decimal source strings and the decimal string representation
of existing validated numeric profile goals. This preserves that validated value;
it does not recover precision lost by the profile's existing float-based contract.
Boundary decisions are not rounded, and ambient decimal precision does not change them.

## Provenance, alternatives and limits

`totals` reports per-component results and reasons, with the original compensation
assessment nested intact. `excluded_employer_components` means components outside
total alignment, not excluded opportunities. External context stays attributable in
the nested assessment and never contributes to the comparison.

`summary` is `no_disclosed_total`, `single_disclosed_total` or
`multiple_disclosed_totals_require_review`. Multiple totals all remain visible; the
service neither chooses a favorable alternative nor merges packages. There is no
overall acceptance/exclusion decision or automatic compensation matching score.
Other discovery filters/eligibility remain separate from this comparison.

Comparison/schema version 1 binds source revision, complete profile hash and full
policy hash, with a reproducible `comparison_hash`. Profile/goal edits change that
binding without invalidating the source-only pay review or modifying source facts.
Changing policy contents/version also changes the comparison hash. The existing
`--review` output without `--compare-policy` remains unchanged. Historical source
selection still requires explicit `--revision`; verify temporal applicability yourself.

Policies/reviews use the bounded safe loader and redacted diagnostics. `--compare-policy`
requires a reviewed document and cannot accompany `--template`. Successful comparison
exits 0 for any alignment, including below/unknown/not-comparable; configuration/review
errors exit 2 and storage failures exit 1. Keep private exports ignored: valid output
contains configured goals and review notes. Quotes prove textual presence, not numeric
interpretation or authenticated human review.

Separately reviewed [package relationships](COMPENSATION-PACKAGES.md) now support
explicit memberships and alternatives, without selecting or summing offers. This
option is separate from goal comparison. Exhaustive numeric reconciliation,
automatic interpretation, authorized market/dated FX inputs
and real-world quality evaluation remain planned. Synthetic annotations still need
independent review. No new dependency, migration or external service is introduced.
