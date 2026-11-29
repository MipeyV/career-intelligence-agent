from copy import deepcopy
from decimal import localcontext

import pytest
from pydantic import ValidationError

from career_intelligence.analysis.compensation.comparison import (
    CompensationComparisonPolicy,
    compare_compensation,
)
from career_intelligence.analysis.compensation.service import (
    CompensationReview,
    compensation_template,
)
from career_intelligence.config import CandidateProfile
from career_intelligence.shared.validation import ConfigurationError

SOURCE = "Synthetic reviewed total compensation statement."


def revision():
    return {
        "job_id": "synthetic",
        "number": 1,
        "fingerprint": "a" * 64,
        "payload": {"description": SOURCE},
    }


def total(**updates):
    return {
        "id": "total",
        "kind": "total_compensation",
        "minimum": "90000",
        "maximum": "110000",
        "unit": "money",
        "currency": "EUR",
        "period": "annual",
        "tax_basis": "gross",
        "certainty": "target",
        "source": {
            "text": SOURCE,
            "evidence": {"field": "description", "start": 0, "end": len(SOURCE)},
        },
        **updates,
    }


def candidate(target=100000, fallback=90000, currency="EUR"):
    return CandidateProfile.model_validate(
        {
            "schema_version": 1,
            "preferences": {
                "target_roles": ["Engineer"],
                "compensation": {
                    "currency": currency,
                    "target_annual_total": target,
                    "fallback_annual_total": fallback,
                },
            },
        }
    )


def policy(**updates):
    return CompensationComparisonPolicy.model_validate(
        {
            "schema_version": 1,
            "policy_version": "synthetic-v1",
            "tax_basis": "gross",
            "total_certainty": "target",
            **updates,
        }
    )


def review(components=None, **updates):
    return CompensationReview.model_validate(
        {
            **compensation_template(revision()),
            "reviewed_by": "synthetic-reviewer",
            "reviewed_on": "2026-11-29",
            "employer_components": [total()] if components is None else components,
            **updates,
        }
    )


def compare(components=None, profile=None, basis=None, **updates):
    return compare_compensation(
        revision(), review(components, **updates), profile or candidate(), basis or policy()
    )


def test_target_and_fallback_are_compared_independently_without_replacing_either():
    result = compare()
    row = result["totals"][0]
    assert row["target"]["status"] == "overlaps" and row["fallback"]["status"] == "meets"
    assert result["summary"] == "single_disclosed_total"
    assert result["goals"]["target_annual_total"] == "100000.0"
    assert result["goals"]["fallback_annual_total"] == "90000.0"
    assert "decision" not in result


@pytest.mark.parametrize(
    "minimum,maximum,expected",
    [
        ("100000", "100000", "meets"),
        ("100000", None, "meets"),
        (None, "99999.999999", "below"),
        ("0", "0", "below"),
        ("90000", "100000", "overlaps"),
        ("90000", None, "uncertain"),
        (None, "100000", "uncertain"),
        (None, "110000", "uncertain"),
    ],
)
def test_interval_alignment_respects_inclusive_boundary_and_unknown_bounds(
    minimum, maximum, expected
):
    row = compare([total(minimum=minimum, maximum=maximum)])["totals"][0]
    assert row["target"]["status"] == expected


@pytest.mark.parametrize(
    "changes,reason",
    [
        ({"currency": "USD"}, "currency_mismatch_fx_unavailable"),
        ({"currency": None}, "currency_unknown"),
        ({"tax_basis": None}, "disclosed_tax_basis_unknown"),
        ({"tax_basis": "net"}, "tax_basis_mismatch"),
        ({"certainty": None}, "disclosed_certainty_unknown"),
        ({"certainty": "guaranteed"}, "certainty_mismatch"),
        ({"period": "monthly"}, "payment_count_unknown"),
        ({"period": "one_time"}, "one_time_component"),
        ({"minimum": None, "maximum": None}, "amount_unknown"),
    ],
)
def test_different_or_unknown_units_bases_or_payment_terms_stay_not_comparable(changes, reason):
    row = compare([total(**changes)])["totals"][0]
    assert row["target"]["status"] == "not_comparable"
    assert reason in row["comparability_reasons"]


@pytest.mark.parametrize("missing", ["tax_basis", "total_certainty"])
def test_unknown_comparison_basis_never_matches_an_unknown_source_by_coincidence(missing):
    basis = policy(**{missing: None})
    source_field = "tax_basis" if missing == "tax_basis" else "certainty"
    row = compare([total(**{source_field: None})], basis=basis)["totals"][0]
    assert row["target"]["status"] == "not_comparable"
    assert any(value.startswith("comparison_") for value in row["comparability_reasons"])


def test_unknown_thresholds_are_not_filled_and_fallback_is_not_a_silent_floor():
    result = compare(profile=candidate(fallback=None))
    assert result["totals"][0]["fallback"]["status"] == "threshold_unknown"
    assert result["totals"][0]["target"]["status"] == "overlaps"
    result = compare(profile=candidate(target=None, fallback=None))
    assert result["totals"][0]["target"]["status"] == "threshold_unknown"
    assert result["goals"]["target_annual_total"] is None


def test_base_pay_and_external_total_context_never_substitute_for_a_disclosed_total():
    context = {
        "id": "market",
        "kind": "total_compensation",
        "minimum": "200000",
        "unit": "money",
        "currency": "EUR",
        "period": "annual",
        "publisher": "Synthetic",
        "reference": "Local",
        "evidence_refs": ["Synthetic record"],
    }
    estimate = {
        "id": "estimate",
        "kind": "total_compensation",
        "minimum": "250000",
        "method": "Synthetic",
        "assumptions": ["Synthetic"],
        "evidence_refs": ["Synthetic estimate"],
    }
    result = compare(
        [total(id="base", kind="base_salary", minimum="200000", maximum=None)],
        benchmarks=[context],
        estimates=[estimate],
    )
    assert result["summary"] == "no_disclosed_total" and result["totals"] == []
    assert result["excluded_employer_components"] == [
        {"component_id": "base", "reason": "not_disclosed_total"}
    ]
    assert result["compensation_assessment"]["benchmarks"][0]["origin"] == "external_benchmark"


def test_alternative_totals_are_all_reported_without_selecting_a_favorable_package():
    result = compare(
        [
            total(id="lower", minimum="80000", maximum="90000"),
            total(id="higher", minimum="120000", maximum="130000"),
        ]
    )
    assert result["summary"] == "multiple_disclosed_totals_require_review"
    assert [row["target"]["status"] for row in result["totals"]] == ["below", "meets"]
    assert "overall_alignment" not in result and "overall_score" not in result


def test_only_explicit_source_count_allows_recurring_total_comparison():
    component = total(minimum="10000", maximum=None, period="monthly")
    component["payments_per_year"] = {"count": 12, "source": component["source"]}
    result = compare([component])
    assert result["totals"][0]["target"]["status"] == "meets"
    assert result["totals"][0]["annual_amount"]["minimum"] == "120000"


def test_invalid_evidence_is_checked_even_when_the_component_cannot_be_compared():
    component = total(kind="base_salary")
    component["source"]["text"] = "Unsupported quote"
    with pytest.raises(ConfigurationError):
        compare([component])


@pytest.mark.parametrize(
    "values",
    [
        {"tax_basis": "unknown"},
        {"total_certainty": "any"},
        {"policy_version": " "},
        {"target_annual_total": 50000},
    ],
)
def test_comparison_policy_cannot_invent_goals_or_unsupported_bases(values):
    with pytest.raises(ValidationError):
        policy(**values)


def test_comparison_is_exact_for_validated_targets_and_independent_of_decimal_context():
    with localcontext() as ctx:
        ctx.prec, ctx.Emax, ctx.Emin = 2, 2, -2
        result = compare(
            [total(minimum="100000", maximum="100000")],
            profile=candidate(target=100000.000001, fallback=None),
        )
    assert result["totals"][0]["target"]["status"] == "below"


def test_hashes_bind_profile_goals_policy_and_review_without_mutating_any_inputs():
    profile, basis, document = candidate(), policy(), review()
    before = deepcopy((profile.model_dump(), basis.model_dump(), document.model_dump()))
    result = compare_compensation(revision(), document, profile, basis)
    assert result == compare_compensation(revision(), document, profile, basis)
    assert before == (profile.model_dump(), basis.model_dump(), document.model_dump())
    changed = compare_compensation(revision(), document, candidate(target=110000), basis)
    assert (
        changed["profile_hash"] != result["profile_hash"]
        and changed["comparison_hash"] != result["comparison_hash"]
    )
    assert (
        changed["compensation_assessment"]["assessment_hash"]
        == result["compensation_assessment"]["assessment_hash"]
    )
    changed = compare_compensation(revision(), document, profile, policy(policy_version="v2"))
    assert (
        changed["policy_hash"] != result["policy_hash"]
        and changed["comparison_hash"] != result["comparison_hash"]
    )
