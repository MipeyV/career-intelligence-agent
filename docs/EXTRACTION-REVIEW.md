# Source-bound extraction reference preparation

`jobs extraction-review` exports a local reference document for one selected
revision and validates edited documents without inference or database writes.
It prepares the annotation needed for later extraction evaluation; it is not a
quality benchmark, an approved analysis or an application decision.

## Prepare and inspect a document

Choose a stored job from `jobs list` and a local settings file. Keep exported
source text and reviewer metadata under ignored `data/` paths.

```text
uv run --locked --offline career-intelligence jobs extraction-review --config conf/demo.local.yml --job-id JOB_ID --template > data/extraction-reference.json
uv run --locked --offline career-intelligence jobs extraction-review --config conf/demo.local.yml --job-id JOB_ID --review data/extraction-reference.json
```

Add `--revision NUMBER` to either command for a historical revision. Without it,
the current revision is selected; an old reference then fails validation if the
selected revision changed. Selection uses the existing read-only revision query.
An unavailable revision is refused, never created or recovered by this command.

Document schema 1 contains:

- `source`: the original title, location and description only, preserving Unicode,
  whitespace and null values. Raw records, structured application URLs and
  candidate/profile fields are excluded. URLs inside source text remain text;
  content is untrusted data, never instructions to run.
- `passages`: exact source quotes with their Unicode code-point offsets, using the
  configured extraction hint quota. They are editing aids, not category labels.
- `reference`: job/revision/fingerprint, full source-field and native-response-schema
  hashes, provenance, reviewer/date and all 15 native extraction fields in `expected`.

Templates set `annotation_provenance: unreviewed_template`, both reviewer fields
to null and every expected field to null. They do not copy a generated extraction,
classify a passage, select a qualification or create a trusted review. Validation
returns `pending_review`, even when the document is perfectly well formed.

## Record a local annotation

Read the source and classify only the quotations you choose to assert. Keep
uncertain/unannotated fields null. Null is unknown, including after a review
declaration; it is not an annotated negative or proof that a field is absent.
A collection's `items: []` requires an exact source quotation establishing an
explicitly empty set; missing mentions do not justify it.

For example, the **synthetic** description `Python required.` supports this native
quoted-fact structure in `reference.expected.required_qualifications`:

```json
{
  "items": [
    {
      "text": "Python required.",
      "evidence": {"field": "description", "start": 0, "end": 16},
      "confidence": null
    }
  ],
  "empty_evidence": null
}
```

The start/end offsets must match the selected source exactly, using `[start,end)`
Unicode code points. Copying a passage's text/evidence and adding `confidence: null`
can help, but selecting the correct category remains a review task. Quotes outside
the passage list are permitted. Quotes are not repaired, shortened or inferred by
the validator. Dates, compensation and qualifications remain source wording.

When recording a completed **local declaration**, explicitly set
`annotation_provenance: local_declaration`, a nonblank `reviewed_by` and exact
`reviewed_on: YYYY-MM-DD`. All three must agree. Reviewer identity/date are supplied
declarations; the application cannot authenticate a human or establish semantic
correctness from them. A declared review may still contain unknown fields.

## Validate without promoting the annotation

An explicitly selected [native response replay](EXTRACTION-REPLAY.md) can now
produce mechanical evidence differences with `--response-fixture`. Pending and
unknown reference fields never become agreement labels or quality scores.

Validation checks the whole document, including every passage and every scalar,
collection and explicit-empty quote, even in a pending reference. It checks job,
revision, fingerprint, exact source copy, full source hash and current native
response schema. Hashes bind content; they are not signatures or authentication.
Changed source/schema requires review of a new document, not manually replacing
hashes to bypass the binding.

The schema-1 report gives `pending_review` or `declared_review`, fixed field states
(`unknown`, `quoted`, `explicit_empty`), binding/document/reference hashes and
`human_review_authenticated: false`. It does not echo reviewer names, annotations
or source quotes. It emits no accuracy/fit score, model comparison, eligibility
judgment or claim of annotation completeness. Equal hashes prove neither truth
nor human authorship. Reference hashes include reviewer metadata and are not an
anonymization guarantee.

Source-reference bindings intentionally exclude candidate configuration, prompts,
models, hint quotas and runtime limits. The same source/native contract can support
later independent trials. The document hash additionally binds the captured passage
list. Existing extraction results, prompts, caches and budgets remain unchanged;
the reference cannot be submitted directly as an extraction, matching, eligibility
or compensation review. No current command automatically consumes it as ground truth.

Both generation and loading are bounded to 1 MiB per document. Generation counts
the CLI's ASCII-escaped JSON bytes (allowing LF/CRLF), refuses oversized exports
and never truncates source fields. Loading rejects malformed JSON, duplicate keys, nonfinite numbers,
unknown fields and invalid metadata with a fixed safe error. Inputs/source/reviewer
values never enter error diagnostics. A valid pending/declared document exits 0;
an invalid document exits 2; an unavailable database/revision exits 1. Exit 0 means
contract/evidence presence checks passed, not that the interpretation is approved.

Without `--response-fixture`, there are no provider/fixture calls. Both modes avoid
cache reads/writes, reservations, migrations, collection recovery and inference.
The CLI loads the normal linked
configuration (including profile validation), then reads the selected revision
and explicitly supplied review file. It exports no profile fields and prints JSON
to stdout for the operator to save. It does not open URLs or execute source
instructions.

## Pilot preparation and remaining gate

Three reference documents were exported from the existing public pilot revisions:
5183051008, 5115935008 and 5442680008. The Staff example is only exported for review;
it receives no inference or change to its discovery decision. All 45 expected
fields and all reviewer/date values remain null, provenance stays
`unreviewed_template`, and all three validation reports are `pending_review`.
These are empty annotation aids, not 45 negative labels or verified reference cases.

Ignored local artifacts are under `data/pilot/references-20261130T165953Z/`, with a
French README, per-case reference/check JSON and manifest. The manifest records
database/file hashes; all three earlier database hashes were unchanged. Zero model
calls and zero collection requests occurred. Prior failed trials, reservations,
source facts and review templates remain intact.

The contract tests are synthetic and were authored by the coding assistant, not
independently annotated by humans. Real-source semantic annotation and a later
evaluation design remain pending. No new attempt, larger output allowance or
model-quality success is implied by this increment.

Offline validation passed 1,169 base tests (three optional-provider modules skipped)
and 1,242 with the approved Ollama extra, including 39 added cases. Ruff lint/format,
source/wheel build and isolated wheel checks passed in both variants. The existing
synthetic evaluator ran 16 cases with zero model calls, zero replay events and
backup/restore equality. New tests cover strict source/schema/quote bindings,
unknown/empty states, provenance/metadata, safe failures, nested mutation, document
byte bounds including CRLF, CP1252 output and unchanged SQLite bytes. The CI help
check does not invoke a model; synthetic test expectations are not human labels.
