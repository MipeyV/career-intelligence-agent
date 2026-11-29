# Reviewed compensation provenance (2.4a)

`jobs compensation` reads a locally reviewed document bound to an immutable job
revision. It preserves separate employer components, external benchmarks and
estimates, with attributable evidence. It is offline and read-only: no model,
external benchmark service, FX lookup, tax calculation or state change is invoked.
Scope is `reviewed_compensation_only`, not a complete pay-package valuation.

## Prepare a disposable example

Create ignored `conf/pay-demo.local.yml` using only public synthetic data:

```yaml
schema_version: 1
profile_file: profile.example.yml
companies_file: companies.yml
database_path: ../data/pay-demo/jobs.sqlite3
```

Persist the [synthetic compensation posting](../tests/fixtures/greenhouse/compensation.json)
and take its job ID from `jobs list`:

```text
uv run --locked --offline career-intelligence collect --config conf/pay-demo.local.yml --fixture tests/fixtures/greenhouse/compensation.json --persist
uv run --locked --offline career-intelligence jobs list --config conf/pay-demo.local.yml
```

Generate an unreviewed template, replacing `JOB_ID`. PowerShell example:

```powershell
uv run --locked --offline career-intelligence jobs compensation --config conf/pay-demo.local.yml --job-id JOB_ID --template | Set-Content -Encoding utf8 data/pay-demo/review.local.yml
```

Keep the generated identity/fingerprint fields. Read the source and fill
`reviewed_by` and an exact `reviewed_on` date after checking every interpretation.
The initial null reviewer metadata deliberately prevents assessment. Metadata is a
declaration, not authentication or independent verification of human review.

For that fixture, this is one employer-component entry, not a complete review:

```yaml
id: base
kind: base_salary
minimum: "5000.50"
maximum: "6000.75"
unit: money
currency: EUR
period: monthly
tax_basis: gross
certainty: null
source:
  text: "Gross base salary: EUR 5000.50 to 6000.75 per month, paid 13 times per year."
  evidence: {field: description, start: 0, end: 76}
payments_per_year:
  count: 13
  source:
    text: "paid 13 times per year"
    evidence: {field: description, start: 53, end: 75}
```

Place it in `employer_components` in the template, keeping other unknown sections
null. Those offsets are zero-based Unicode code points; verify them when using a
different source. Then assess:

```text
uv run --locked --offline career-intelligence jobs compensation --config conf/pay-demo.local.yml --job-id JOB_ID --review data/pay-demo/review.local.yml
```

The example annualizes the base interval to EUR 65006.50–78009.75 using the explicitly
reviewed count of 13. It does not establish guaranteed pay or total compensation.
`--revision` explicitly selects a historical revision; otherwise latest is used.
Revision changes invalidate older reviews. Profile/preferences are not bound because
this command describes source pay rather than candidate fit or target alignment.

## Distinct components and origins

Every record has a globally unique `id`, a `kind` (`base_salary`, `bonus`, `equity`,
`signing_bonus`, `total_compensation` or `other`) and nullable amount/unit/currency/
period/tax-basis/certainty/reference-date/confidence fields. Money bounds are exact
nonnegative decimal strings with up to 15 integer and 6 fractional digits. Native
numbers, negative values, scientific notation and nonfinite values are rejected.
Zero is explicit zero; a missing bound remains null. Currency labels have a three
uppercase-letter syntax check, not independent ISO-code or conversion validation.

| Section | Required provenance | Output origin |
| --- | --- | --- |
| `employer_components` | Exact quote/span from the selected posting | `employer_disclosed` |
| `benchmarks` | Publisher, reference and 1–16 evidence references | `external_benchmark` |
| `estimates` | Method, 1–16 assumptions and evidence references | `estimate` |

External references are opaque local review records: nothing is opened, fetched or
independently verified. Their amounts remain separate and are not annualized by this
increment. A benchmark/estimate never replaces an employer disclosure or establishes
employer pay. Reference dates retain year/month/day precision; absent dates stay null.
Confidence is a nullable reviewer declaration, not calibrated accuracy.

Unknown employer compensation is null. An explicitly empty employer list needs
`empty_employer_evidence`, with an exact quote establishing that reviewed absence.
Undisclosed pay ordinarily remains null, not an empty/zero package. External empty
lists mean no selected context records, not absence of real-world market data.
Each section accepts at most 64 records, with at most 128 records across all origins.
Safe YAML is limited to 1 MiB, with no aliases, duplicate keys or unsupported fields.

## Conservative annual normalization

Only monetary employer components with known currency and at least one known bound
can produce an `annual_amount`. Stated annual values retain a factor of one. For
monthly/weekly/daily/hourly rates, `payments_per_year.count` must be explicitly
reviewed and carry its own exact source quote. For hourly rates it is annual paid
hours, for daily rates annual paid days, and similarly for weeks/payments. No 12/13
months, 52 weeks, hours, working days or recurring schedule are silently assumed.

Arithmetic uses an isolated decimal context; annualized endpoints preserve missing
bounds and do not depend on binary floats or ambient decimal precision. Output
records the factor and `stated_annual` or `reviewed_source_payment_count` basis,
retaining the original component and source parameters. This is a normalization
of the reviewed rate/schedule, not a guarantee of actual variable/target payout.
Gross/net and certainty remain as declared, including unknown; no conversion occurs.

Signing bonuses and one-time amounts never enter an annual amount. Shares and
percentages remain nonmonetary: there is no assumed share price, exchange rate,
bonus denominator or percentage-to-money conversion. Equity is annual only when a
monetary annual value was explicitly reviewed; other equity valuation/vesting stays
unresolved. Unsupported cases retain the original component and explicit reasons.

No components are summed, even if all are known. In particular base+bonus+equity
is not silently turned into total compensation, and stated total is not added to
its components. `employer_disclosed_total_ids` identifies explicit employer total
records without merging alternatives or choosing a preferred figure.

Every employer quote, including payment-count/empty evidence and nonannualized
components, is validated. One unsupported quote invalidates the whole assessment.
Matching text proves presence, not that amounts, unit, kind, counts or certainty
were interpreted correctly. Actual human review remains necessary.

Output/schema/evaluator version 1 retains source binding, provenance and review/
assessment hashes. Assessment completion (including unknown pay) exits 0; invalid/
stale review/configuration exits 2 and storage failures exit 1. Errors are redacted;
valid exports can contain private notes and should remain ignored. Source facts,
profiles, filtering, matching, ranking and application state are unchanged.

The separately selected [goal comparison](COMPENSATION-COMPARISON.md) now compares
compatible explicit employer totals with current target/fallback goals. Source-only
assessment output remains unchanged when that option is absent.

Separately reviewed [package relationships](COMPENSATION-PACKAGES.md) now link
components to explicit totals and record alternatives, with individual bound
checks and no summation or selected offer. Automatic parsing, exhaustive numeric reconciliation,
authorized benchmark retrieval, dated FX and equity valuation remain planned.
Tests use synthetic data; independent annotation review and real-world accuracy
measurement remain pending. No new dependency or database migration is introduced.
