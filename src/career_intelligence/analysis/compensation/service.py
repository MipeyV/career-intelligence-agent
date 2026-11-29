"""Reviewed compensation components with explicit provenance and exact arithmetic."""

from decimal import Context, Decimal, localcontext
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import Field, field_validator, model_validator

from career_intelligence.shared.dates import date_bounds, exact_date
from career_intelligence.shared.evidence import SourceQuote
from career_intelligence.shared.hashing import canonical_hash
from career_intelligence.shared.validation import ConfigModel, ConfigurationError
from career_intelligence.shared.yaml import load_model

COMPENSATION_VERSION = 1
Text = Annotated[str, Field(min_length=1, max_length=4096)]
Amount = Annotated[str, Field(pattern=r"^(?:0|[1-9][0-9]{0,14})(?:\.[0-9]{1,6})?$", max_length=22)]
Refs = Annotated[list[Text], Field(min_length=1, max_length=16)]


class _PayComponent(ConfigModel):
    id: Annotated[str, Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=64)]
    kind: Literal["base_salary", "bonus", "equity", "signing_bonus", "total_compensation", "other"]
    minimum: Amount | None = None
    maximum: Amount | None = None
    unit: Literal["money", "shares", "percentage"] | None = None
    currency: Annotated[str, Field(pattern=r"^[A-Z]{3}$")] | None = None
    period: Literal["annual", "monthly", "weekly", "daily", "hourly", "one_time"] | None = None
    tax_basis: Literal["gross", "net"] | None = None
    certainty: Literal["guaranteed", "variable", "target"] | None = None
    reference_date: Text | None = None
    confidence: Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)] | None = None

    @field_validator("reference_date")
    @classmethod
    def valid_date(cls, value):
        if value is not None:
            date_bounds(value)
        return value

    @model_validator(mode="after")
    def ordered_range(self) -> Self:
        if self.minimum is not None and self.maximum is not None:
            if Decimal(self.minimum) > Decimal(self.maximum):
                raise ValueError("compensation bounds must be ordered")
        if self.unit in ("shares", "percentage") and self.currency is not None:
            raise ValueError("nonmonetary units cannot declare a currency")
        return self


class PaymentsPerYear(ConfigModel):
    count: Annotated[int, Field(ge=1, le=10000)]
    source: SourceQuote


class EmployerComponent(_PayComponent):
    source: SourceQuote
    payments_per_year: PaymentsPerYear | None = None

    @model_validator(mode="after")
    def explicit_annualization(self) -> Self:
        if self.payments_per_year is not None and (
            self.period not in ("monthly", "weekly", "daily", "hourly")
            or self.kind in ("equity", "signing_bonus")
        ):
            raise ValueError("payment counts require a recurring-rate component")
        return self


class ExternalBenchmark(_PayComponent):
    publisher: Text
    reference: Text
    evidence_refs: Refs


class PayEstimate(_PayComponent):
    method: Text
    assumptions: Refs
    evidence_refs: Refs


class CompensationReview(ConfigModel):
    schema_version: Literal[1]
    job_id: Text
    revision: Annotated[int, Field(ge=1)]
    revision_fingerprint: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    reviewed_by: Text
    reviewed_on: Text
    employer_components: Annotated[list[EmployerComponent], Field(max_length=64)] | None
    empty_employer_evidence: SourceQuote | None = None
    benchmarks: Annotated[list[ExternalBenchmark], Field(max_length=64)] | None
    estimates: Annotated[list[PayEstimate], Field(max_length=64)] | None

    @model_validator(mode="after")
    def explicit_review(self) -> Self:
        exact_date(self.reviewed_on)
        if (self.employer_components == []) != (self.empty_employer_evidence is not None):
            raise ValueError("only explicit empty employer compensation needs absence evidence")
        components = [
            *(self.employer_components or []),
            *(self.benchmarks or []),
            *(self.estimates or []),
        ]
        if len(components) > 128 or len({item.id for item in components}) != len(components):
            raise ValueError("compensation IDs must be unique with at most 128 total records")
        return self


def compensation_template(revision: dict) -> dict:
    return {
        "schema_version": 1,
        "job_id": revision["job_id"],
        "revision": revision["number"],
        "revision_fingerprint": revision["fingerprint"],
        "reviewed_by": None,
        "reviewed_on": None,
        "employer_components": None,
        "empty_employer_evidence": None,
        "benchmarks": None,
        "estimates": None,
    }


def load_compensation_review(path: Path) -> CompensationReview:
    try:
        return load_model(path, CompensationReview)
    except ConfigurationError:
        raise ConfigurationError(
            "Cannot load compensation review; check readability, safe YAML, "
            "the 1 MiB limit and the compensation schema"
        ) from None


def _validate_quote(quote, revision):
    value = revision["payload"].get(quote.evidence.field)
    if (
        not isinstance(value, str)
        or quote.evidence.end > len(value)
        or value[quote.evidence.start : quote.evidence.end] != quote.text
    ):
        raise ConfigurationError("Compensation review contains unsupported source evidence")


def _annual_amount(component):
    reasons = []
    if component.minimum is None and component.maximum is None:
        reasons.append("amount_unknown")
    if component.unit != "money":
        reasons.append("unit_unknown" if component.unit is None else "nonmonetary_unit")
    if component.unit == "money" and component.currency is None:
        reasons.append("currency_unknown")
    if component.kind == "signing_bonus" or component.period == "one_time":
        reasons.append("one_time_component")
    elif component.period is None:
        reasons.append("period_unknown")
    elif component.period != "annual":
        if component.kind == "equity":
            reasons.append("equity_valuation_or_vesting_unresolved")
        elif component.payments_per_year is None:
            reasons.append("payment_count_unknown")
    if reasons:
        return None, reasons
    factor = 1 if component.period == "annual" else component.payments_per_year.count
    with localcontext(Context(prec=40)):
        amounts = {
            name: format(Decimal(value) * factor, "f") if value is not None else None
            for name, value in (("minimum", component.minimum), ("maximum", component.maximum))
        }
    return {
        **amounts,
        "currency": component.currency,
        "tax_basis": component.tax_basis,
        "certainty": component.certainty,
        "period": "annual",
        "factor": factor,
        "basis": "stated_annual"
        if factor == 1 and component.period == "annual"
        else "reviewed_source_payment_count",
    }, []


def assess_compensation(revision: dict, review: CompensationReview) -> dict:
    """Normalize only reviewed employer components; never sum or convert currencies."""
    if (review.job_id, review.revision, review.revision_fingerprint) != (
        revision["job_id"],
        revision["number"],
        revision["fingerprint"],
    ):
        raise ConfigurationError("Compensation review does not match the selected job revision")
    if review.empty_employer_evidence is not None:
        _validate_quote(review.empty_employer_evidence, revision)
    normalized = None if review.employer_components is None else []
    for component in review.employer_components or []:
        _validate_quote(component.source, revision)
        if component.payments_per_year is not None:
            _validate_quote(component.payments_per_year.source, revision)
        annual, reasons = _annual_amount(component)
        normalized.append(
            {
                "origin": "employer_disclosed",
                "component": component.model_dump(mode="json"),
                "annual_amount": annual,
                "normalization_reasons": reasons,
            }
        )
    result = {
        "schema_version": 1,
        "compensation_version": COMPENSATION_VERSION,
        "scope": "reviewed_compensation_only",
        "job_id": review.job_id,
        "revision": review.revision,
        "revision_fingerprint": review.revision_fingerprint,
        "reviewed_by": review.reviewed_by,
        "reviewed_on": review.reviewed_on,
        "review_hash": canonical_hash(review.model_dump(mode="json")),
        "employer_components": normalized,
        "empty_employer_evidence": review.empty_employer_evidence.model_dump()
        if review.empty_employer_evidence
        else None,
        "benchmarks": [
            {"origin": "external_benchmark", "component": item.model_dump(mode="json")}
            for item in review.benchmarks
        ]
        if review.benchmarks is not None
        else None,
        "estimates": [
            {"origin": "estimate", "component": item.model_dump(mode="json")}
            for item in review.estimates
        ]
        if review.estimates is not None
        else None,
        "employer_disclosed_total_ids": [
            item.id
            for item in review.employer_components or []
            if item.kind == "total_compensation"
        ],
    }
    return {
        **result,
        "assessment_hash": canonical_hash({"version": COMPENSATION_VERSION, "result": result}),
    }
