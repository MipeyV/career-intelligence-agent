# Reviewed employer packages and alternatives (2.4c)

`jobs compensation --review PAY_REVIEW --packages-review PACKAGE_REVIEW` links
reviewed employer components to disclosed totals, keeps explicitly reviewed
alternatives separate and checks each included component individually. It is
offline and read-only. No sum, selected offer, inferred relationship, profile-goal
comparison, FX lookup, model call or state change is produced.

This is a review of selected relationships, not a complete package valuation.
Quotes establish textual presence, not correct interpretation or authenticated
human review. A reviewer must actually check the source and all relationships.

## Prepare an example

Use the ignored settings/database from [the compensation guide](COMPENSATION.md)
and persist the [public synthetic package fixture](../tests/fixtures/greenhouse/compensation_packages.json):

```text
uv run --locked --offline career-intelligence collect --config conf/pay-demo.local.yml --fixture tests/fixtures/greenhouse/compensation_packages.json --persist
uv run --locked --offline career-intelligence jobs list --config conf/pay-demo.local.yml
```

Generate a source-pay template with `jobs compensation --template`, retaining the
job identity/fingerprint. After reading that synthetic posting, complete the local
source review's reviewer/date metadata and these three `employer_components`:

| ID | Kind | Minimum and maximum | Source description offsets |
| --- | --- | --- | --- |
| `total-a` | `total_compensation` | `"100000"` | 0-124 |
| `total-b` | `total_compensation` | `"110000"` | 125-258 |
| `base` | `base_salary` | `"80000"` | 0-124 |

For each record set `unit: money`, `currency: EUR`, `period: annual`,
`tax_basis: gross`, `certainty: guaranteed` and `reference_date: "2026-11-29"`.
Its `source.text` must be the exact corresponding sentence below, with field
`description` and the stated zero-based Unicode `[start, end)` offsets. Leave
unreviewed external sections null. These amounts are synthetic, not personal goals.

Generate a separate package template after validating that source-pay review,
replacing `JOB_ID`:

```powershell
uv run --locked --offline career-intelligence jobs compensation --config conf/pay-demo.local.yml --job-id JOB_ID --review data/pay-demo/pay.local.yml --packages-template | Set-Content -Encoding utf8 data/pay-demo/packages.local.yml
```

Keep the generated identity and `compensation_review_hash`. After actual local
review, fill `reviewed_by` and an exact `reviewed_on` date. Replace `packages` and
`alternatives` with this excerpt; do not introduce YAML aliases:

```yaml
packages:
  - id: a
    label: Option A
    source:
      text: "Option A includes annual gross guaranteed total EUR 100000 and annual gross guaranteed base EUR 80000, effective 2026-11-29."
      evidence: {field: description, start: 0, end: 124}
    total:
      component_id: total-a
      source:
        text: "Option A includes annual gross guaranteed total EUR 100000 and annual gross guaranteed base EUR 80000, effective 2026-11-29."
        evidence: {field: description, start: 0, end: 124}
    members:
      - component_id: base
        source:
          text: "Option A includes annual gross guaranteed total EUR 100000 and annual gross guaranteed base EUR 80000, effective 2026-11-29."
          evidence: {field: description, start: 0, end: 124}
  - id: b
    label: Option B
    source:
      text: "Option B includes annual gross guaranteed total EUR 110000 and the same annual gross guaranteed base EUR 80000, effective 2026-11-29."
      evidence: {field: description, start: 125, end: 258}
    total:
      component_id: total-b
      source:
        text: "Option B includes annual gross guaranteed total EUR 110000 and the same annual gross guaranteed base EUR 80000, effective 2026-11-29."
        evidence: {field: description, start: 125, end: 258}
    members:
      - component_id: base
        source:
          text: "Option B includes annual gross guaranteed total EUR 110000 and the same annual gross guaranteed base EUR 80000, effective 2026-11-29."
          evidence: {field: description, start: 125, end: 258}
alternatives:
  - id: choice
    package_ids: [a, b]
    source:
      text: "Choose either Option A or Option B."
      evidence: {field: description, start: 259, end: 294}
```

Run the reviewed check:

```text
uv run --locked --offline career-intelligence jobs compensation --config conf/pay-demo.local.yml --job-id JOB_ID --review data/pay-demo/pay.local.yml --packages-review data/pay-demo/packages.local.yml
```

The example retains both alternatives and reports `base` in `shared_member_ids`.
Both individual checks are `no_proven_individual_conflict`. This does not establish
that either total equals all its components, that the composition is exhaustive,
or that the alternative is available/eligible/preferred for the candidate.

## Relationship and evidence rules

A package has a unique local ID/label, its own source quote, exactly one reference
to an employer `total_compensation` record and nullable included `members`. Every
reference has its own source quote establishing the reviewed relationship.
Members must reference non-total employer records. Benchmarks, estimates, unknown
IDs and totals used as members are rejected, even when amounts are not comparable.
Each total can belong to one selected package. Members can be shared between
packages when each membership is separately reviewed/evidenced; sharing is exposed
but never counted as additional pay.

An alternative group explicitly names at least two known, distinct packages and
carries source evidence. Groups are disjoint: no inferred/transitive alternatives,
shared group membership or favorable selection is allowed. Packages outside a
group retain unknown relationships to other packages; absence of a group does not
mean packages can be combined.

`packages`/`alternatives` null means no relationship selection is known. An empty
list means no records selected in that review, not source-confirmed absence of all
real-world packages or alternatives. Within a selected package, `members: null`
means unknown composition; `members: []` requires `empty_members_evidence`, and
that evidence is invalid with null/nonempty members. No package composition is
inferred from amounts, names or source text. Unassigned employer records remain
visible, and all original employer quotes are checked before any relationship.

Safe YAML is limited to 1 MiB; aliases/duplicate keys/extra fields are rejected.
Limits: 32 packages, 64 members per package, 128 total membership references and
16 alternative groups with at most 32 package IDs each. IDs/review metadata and
quotes use the existing bounded strict contracts. One unsupported quote or invalid
reference rejects the entire output; no favorable partial result is emitted.

## Individual checks and their limits

Existing source-backed annual normalization is reused unchanged. Each member is
compared separately to its associated disclosed total only if both annual amounts
exist and currency, gross/net basis, certainty and reference date are known and
identical. Reference dates must match as written, including precision; a missing
date stays unknown. This does not independently verify temporal applicability.
No FX, tax conversion, schedule, guaranteed payout or equity valuation is inferred.

| Status | Meaning |
| --- | --- |
| `not_comparable` | Normalization or a known compatible basis/date is missing; reasons are retained |
| `unknown` | A member minimum or total maximum is missing |
| `individual_lower_bound_exceeds_total_upper` | On the reviewed compatible basis, this included member's minimum exceeds the total's maximum |
| `no_proven_individual_conflict` | That one inequality is not established; this does not prove consistency |

Comparisons use exact Decimal endpoints, including equality, independently of the
ambient decimal context. Components are never summed, either together or with a
disclosed total. Two individually small members may collectively exceed a total;
that situation is outside this individual check. Bonuses/one-time payments/shares
that cannot be annualized remain visible and uncombined. There is no overall
package acceptance, compensation score or automatic filtering/ranking decision.

## Binding and operation

Schema/package evaluator version 1 binds job, selected revision/fingerprint and
the hash of the entire source-pay review, including external context and reviewer
metadata. Any source-pay review change requires reviewing these relationships
again. Package review and reconciliation hashes retain the full relationship
evidence/provenance; the original source assessment is nested unchanged.
Profile/goal changes do not invalidate this source-only relationship review.

Default selection is latest; historical selection requires `--revision`. The
package options require `--review`, and are mutually exclusive with each other
and `--compare-policy`. Source-only assessment and existing goal comparison retain
their contracts when the package option is absent. Combining goal alignment with
package selection is not implemented.

Successful assessment exits 0 even for conflicts/unknowns; invalid/stale review
or configuration exits 2 and storage failures exit 1. Valid exports may contain
private review notes, so keep them ignored. Source/filter/eligibility/matching/
ranking/application state remains unchanged. No dependency or migration is added.
Automatic interpretation, exhaustive numeric reconciliation, authorized benchmarks/
dated FX and real-world quality measurement remain planned. Synthetic annotation
provenance still requires independent human review.
