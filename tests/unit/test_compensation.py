from copy import deepcopy
from decimal import localcontext

import pytest
from pydantic import ValidationError

from career_intelligence.analysis.compensation.service import (
    CompensationReview,
    assess_compensation,
    compensation_template,
)
from career_intelligence.shared.validation import ConfigurationError

SOURCE = "Synthetic salary and payment-count statement."


def revision():
    return {
        "job_id": "synthetic",
        "number": 1,
        "fingerprint": "a" * 64,
        "payload": {"description": SOURCE, "title": "Engineer", "location": None},
    }


def quote():
    return {"text": SOURCE, "evidence": {"field": "description", "start": 0, "end": len(SOURCE)}}


def component(**updates):
    return {
        "id": "base",
        "kind": "base_salary",
        "minimum": "5000.50",
        "maximum": "6000.75",
        "unit": "money",
        "currency": "EUR",
        "period": "monthly",
        "tax_basis": None,
        "certainty": None,
        "source": quote(),
        **updates,
    }


def review(components=None, **updates):
    return CompensationReview.model_validate(
        {
            **compensation_template(revision()),
            "reviewed_by": "synthetic-reviewer",
            "reviewed_on": "2026-11-29",
            "employer_components": components,
            **updates,
        }
    )


def assess(components=None, **updates):
    return assess_compensation(revision(), review(components, **updates))


def test_unknown_and_explicit_empty_disclosures_are_distinct_and_need_source_evidence():
    unknown = assess()
    assert unknown["employer_components"] is None and unknown["benchmarks"] is None
    empty = assess([], empty_employer_evidence=quote(), benchmarks=[], estimates=[])
    assert empty["employer_components"] == empty["benchmarks"] == empty["estimates"] == []
    with pytest.raises(ValidationError):
        review([])
    with pytest.raises(ValidationError):
        review(None, empty_employer_evidence=quote())


def test_monthly_pay_never_assumes_12_or_13_payments_and_exact_declared_count_is_auditable():
    assert assess([component()])["employer_components"][0]["annual_amount"] is None
    result = assess([component(payments_per_year={"count": 13, "source": quote()})])
    annual = result["employer_components"][0]["annual_amount"]
    assert annual["minimum"] == "65006.50" and annual["maximum"] == "78009.75"
    assert annual["factor"] == 13 and annual["basis"] == "reviewed_source_payment_count"
    assert annual["tax_basis"] is None and annual["certainty"] is None


@pytest.mark.parametrize(
    "period,count", [("hourly", 1800), ("daily", 200), ("weekly", 48), ("monthly", 12)]
)
def test_recurring_rates_require_explicit_annual_count_instead_of_schedule_assumptions(
    period, count
):
    result = assess(
        [
            component(
                minimum="0.10",
                maximum=None,
                period=period,
                payments_per_year={"count": count, "source": quote()},
            )
        ]
    )
    annual = result["employer_components"][0]["annual_amount"]
    assert annual["minimum"] == f"{count // 10}.{count % 10}0"
    assert annual["maximum"] is None


def test_annual_disclosure_is_preserved_without_inferring_total_or_guaranteed_cash():
    result = assess([component(period="annual", certainty="target", kind="bonus")])
    annual = result["employer_components"][0]["annual_amount"]
    assert annual["minimum"] == "5000.50" and annual["certainty"] == "target"
    assert annual["basis"] == "stated_annual"
    assert result["employer_disclosed_total_ids"] == []
    assert "total_compensation" not in result


@pytest.mark.parametrize(
    "changes,reason",
    [
        ({"minimum": None, "maximum": None}, "amount_unknown"),
        ({"unit": None}, "unit_unknown"),
        ({"currency": None}, "currency_unknown"),
        ({"period": None}, "period_unknown"),
        ({"period": "one_time"}, "one_time_component"),
        ({"kind": "signing_bonus", "period": "annual"}, "one_time_component"),
        ({"kind": "equity"}, "equity_valuation_or_vesting_unresolved"),
        (
            {"kind": "equity", "unit": "shares", "currency": None, "period": "annual"},
            "nonmonetary_unit",
        ),
        (
            {"kind": "bonus", "unit": "percentage", "currency": None, "period": "annual"},
            "nonmonetary_unit",
        ),
    ],
)
def test_unknowns_and_nonrecurring_or_nonmonetary_values_never_become_annual_cash(changes, reason):
    row = assess([component(**changes)])["employer_components"][0]
    assert row["annual_amount"] is None and reason in row["normalization_reasons"]


def test_zero_is_preserved_as_explicit_zero_and_open_bounds_remain_unknown():
    annual = assess([component(minimum=None, maximum="0", period="annual")])["employer_components"][
        0
    ]["annual_amount"]
    assert annual["minimum"] is None and annual["maximum"] == "0"


@pytest.mark.parametrize(
    "minimum", [1, 0.1, True, "NaN", "Infinity", "-1", "1e4", "01", "1.0000001", "1" * 16]
)
def test_amounts_are_bounded_exact_nonnegative_decimal_strings(minimum):
    with pytest.raises(ValidationError):
        review([component(minimum=minimum)])


@pytest.mark.parametrize(
    "updates",
    [
        {"minimum": "6000", "maximum": "5000"},
        {"currency": "eur"},
        {"unit": "shares"},
        {"reference_date": "2026-02-30"},
        {"confidence": float("nan")},
        {"payments_per_year": {"count": True, "source": quote()}},
        {"payments_per_year": {"count": 10001, "source": quote()}},
        {"period": "annual", "payments_per_year": {"count": 1, "source": quote()}},
        {"kind": "equity", "payments_per_year": {"count": 12, "source": quote()}},
        {"kind": "signing_bonus", "payments_per_year": {"count": 12, "source": quote()}},
    ],
)
def test_contradictory_or_unbounded_parameters_are_refused(updates):
    with pytest.raises(ValidationError):
        review([component(**updates)])


def test_benchmarks_and_estimates_never_replace_employer_disclosures_or_get_summed():
    benchmark = {
        "id": "market",
        "kind": "total_compensation",
        "minimum": "90000",
        "unit": "money",
        "currency": "USD",
        "period": "annual",
        "publisher": "Synthetic publisher",
        "reference": "Synthetic local report",
        "reference_date": "2026-11",
        "evidence_refs": ["Synthetic market record"],
    }
    estimate = {
        "id": "estimate",
        "kind": "total_compensation",
        "maximum": "120000",
        "unit": "money",
        "currency": "EUR",
        "period": "annual",
        "method": "Synthetic scenario",
        "assumptions": ["Synthetic assumptions"],
        "evidence_refs": ["Synthetic scenario record"],
    }
    result = assess(
        [
            component(period="annual"),
            component(id="stated-total", kind="total_compensation", period="annual"),
        ],
        benchmarks=[benchmark],
        estimates=[estimate],
    )
    assert result["employer_disclosed_total_ids"] == ["stated-total"]
    assert result["benchmarks"][0]["origin"] == "external_benchmark"
    assert result["estimates"][0]["origin"] == "estimate"
    assert result["benchmarks"][0]["component"]["reference_date"] == "2026-11"
    assert "annual_amount" not in result["benchmarks"][0] and "total_compensation" not in result
    with pytest.raises(ValidationError):
        review(benchmarks=[{**benchmark, "evidence_refs": []}])
    with pytest.raises(ValidationError):
        review(estimates=[{**estimate, "assumptions": []}])


@pytest.mark.parametrize(
    "failure", ["job", "revision", "fingerprint", "quote", "count_quote", "empty_quote"]
)
def test_stale_or_unsupported_source_evidence_invalidates_the_entire_review(failure):
    data = review([component(payments_per_year={"count": 12, "source": quote()})]).model_dump()
    if failure == "job":
        data["job_id"] = "different"
    elif failure == "revision":
        data["revision"] = 2
    elif failure == "fingerprint":
        data["revision_fingerprint"] = "b" * 64
    elif failure == "empty_quote":
        data["employer_components"] = []
        data["empty_employer_evidence"] = {**quote(), "text": "Unsupported empty claim"}
    else:
        node = data["employer_components"][0]
        target = node["source"] if failure == "quote" else node["payments_per_year"]["source"]
        target["text"] = "Unsupported quote"
    with pytest.raises(ConfigurationError):
        assess_compensation(revision(), CompensationReview.model_validate(data))


def test_component_count_and_ids_are_bounded_across_all_origins():
    with pytest.raises(ValidationError):
        review([component(), component()])
    with pytest.raises(ValidationError):
        review([component(id=f"pay-{index}") for index in range(65)])


def test_exact_arithmetic_ignores_ambient_precision_and_preserves_inputs_and_hashes():
    document = review(
        [
            component(
                minimum="999999999999999.999999",
                maximum=None,
                payments_per_year={"count": 10000, "source": quote()},
            )
        ]
    )
    before = deepcopy(document.model_dump())
    with localcontext() as ctx:
        ctx.prec = 2
        ctx.Emax = 2
        ctx.Emin = -2
        report = assess_compensation(revision(), document)
    assert (
        report["employer_components"][0]["annual_amount"]["minimum"] == "9999999999999999999.990000"
    )
    assert document.model_dump() == before and report == assess_compensation(revision(), document)
    changed = document.model_dump()
    changed["reviewed_by"] = "Another reviewer"
    assert (
        assess_compensation(revision(), CompensationReview.model_validate(changed))[
            "assessment_hash"
        ]
        != report["assessment_hash"]
    )


def test_unreviewed_template_cannot_be_assessed():
    with pytest.raises(ValidationError):
        CompensationReview.model_validate(compensation_template(revision()))


def test_nonannualized_components_still_require_valid_evidence_and_dates_keep_precision():
    data = review(
        [
            component(
                kind="equity", unit="shares", currency=None, period="annual", reference_date="2026"
            )
        ]
    ).model_dump()
    assert (
        assess_compensation(revision(), CompensationReview.model_validate(data))[
            "employer_components"
        ][0]["component"]["reference_date"]
        == "2026"
    )
    data["employer_components"][0]["source"]["text"] = "Unsupported quote"
    with pytest.raises(ConfigurationError):
        assess_compensation(revision(), CompensationReview.model_validate(data))


def test_ids_are_unique_across_origins_and_total_record_budget_is_enforced():
    benchmark = {
        "id": "base",
        "kind": "base_salary",
        "publisher": "Example",
        "reference": "Local",
        "evidence_refs": ["Synthetic reference"],
    }
    with pytest.raises(ValidationError):
        review([component()], benchmarks=[benchmark])
    employers = [component(id=f"employer-{index}") for index in range(64)]
    benchmarks = [{**benchmark, "id": f"benchmark-{index}"} for index in range(64)]
    assert len(review(employers, benchmarks=benchmarks).benchmarks) == 64
    estimate = {
        "id": "estimate",
        "kind": "base_salary",
        "method": "Synthetic",
        "assumptions": ["Synthetic"],
        "evidence_refs": ["Synthetic reference"],
    }
    with pytest.raises(ValidationError):
        review(employers, benchmarks=benchmarks, estimates=[estimate])
