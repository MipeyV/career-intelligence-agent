from copy import deepcopy
from decimal import localcontext

import pytest
from pydantic import ValidationError

from career_intelligence.analysis.compensation.packages import (
    PackageReview,
    package_template,
    reconcile_packages,
)
from career_intelligence.analysis.compensation.service import (
    CompensationReview,
    assess_compensation,
    compensation_template,
)
from career_intelligence.shared.hashing import canonical_hash
from career_intelligence.shared.validation import ConfigurationError

SOURCE = (
    "Option A includes annual gross guaranteed total EUR 100000 and annual gross guaranteed "
    "base EUR 80000, effective 2026-11-29. Option B includes annual gross guaranteed total "
    "EUR 110000 and the same annual gross guaranteed base EUR 80000, effective 2026-11-29. "
    "Choose either Option A or Option B."
)


def quote(text=SOURCE):
    start = SOURCE.index(text)
    return {
        "text": text,
        "evidence": {"field": "description", "start": start, "end": start + len(text)},
    }


def reference(component_id):
    return {"component_id": component_id, "source": quote()}


def context(*, total=None, member=None, alternatives=False):
    revision = {
        "job_id": "synthetic",
        "number": 1,
        "fingerprint": "a" * 64,
        "payload": {"description": SOURCE, "title": "Engineer", "location": None},
    }
    common = {
        "unit": "money",
        "currency": "EUR",
        "period": "annual",
        "tax_basis": "gross",
        "certainty": "guaranteed",
        "reference_date": "2026-11-29",
        "source": quote(),
    }
    components = [
        {
            **common,
            "id": "total-a",
            "kind": "total_compensation",
            "minimum": "100000",
            "maximum": "100000",
            **(total or {}),
        },
        {
            **common,
            "id": "base",
            "kind": "base_salary",
            "minimum": "80000",
            "maximum": "80000",
            **(member or {}),
        },
    ]
    packages = [
        {
            "id": "a",
            "label": "Option A",
            "source": quote(),
            "total": reference("total-a"),
            "members": [reference("base")],
        }
    ]
    groups = None
    if alternatives:
        components.append(
            {
                **common,
                "id": "total-b",
                "kind": "total_compensation",
                "minimum": "110000",
                "maximum": "110000",
            }
        )
        packages.append(
            {
                "id": "b",
                "label": "Option B",
                "source": quote(),
                "total": reference("total-b"),
                "members": [reference("base")],
            }
        )
        groups = [
            {
                "id": "choice",
                "package_ids": ["a", "b"],
                "source": quote("Choose either Option A or Option B."),
            }
        ]
    compensation = CompensationReview.model_validate(
        {
            **compensation_template(revision),
            "reviewed_by": "synthetic-reviewer",
            "reviewed_on": "2026-11-29",
            "employer_components": components,
        }
    )
    review = PackageReview.model_validate(
        {
            **package_template(revision, compensation),
            "reviewed_by": "synthetic-package-reviewer",
            "reviewed_on": "2026-11-29",
            "packages": packages,
            "alternatives": groups,
        }
    )
    return revision, compensation, review


def check(*, total=None, member=None):
    revision, compensation, review = context(total=total, member=member)
    return reconcile_packages(revision, compensation, review)["packages"][0]["member_checks"][0]


def test_package_template_requires_a_separate_review_and_preserves_the_source_assessment():
    revision, compensation, review = context()
    template = package_template(revision, compensation)
    assert template["reviewed_by"] is template["reviewed_on"] is None
    assert template["packages"] is template["alternatives"] is None
    with pytest.raises(ValidationError):
        PackageReview.model_validate(template)
    result = reconcile_packages(revision, compensation, review)
    assert result["compensation_assessment"] == assess_compensation(revision, compensation)
    assert result["packages"][0]["member_checks"][0]["status"] == "no_proven_individual_conflict"
    assert "profile_hash" not in result and "selected_package_id" not in result
    assert result["unassigned_employer_component_ids"] == []


def test_explicit_alternatives_preserve_shared_members_without_adding_or_selecting():
    revision, compensation, review = context(alternatives=True)
    before = deepcopy((revision, compensation.model_dump(), review.model_dump()))
    result = reconcile_packages(revision, compensation, review)
    assert result["shared_member_ids"] == ["base"]
    assert result["alternatives"][0]["package_ids"] == ["a", "b"]
    assert len(result["packages"]) == 2
    assert result["compensation_assessment"]["employer_disclosed_total_ids"] == [
        "total-a",
        "total-b",
    ]
    assert (revision, compensation.model_dump(), review.model_dump()) == before
    assert result == reconcile_packages(revision, compensation, review)
    assert all("aggregate_amount" not in package for package in result["packages"])


@pytest.mark.parametrize("selection", [None, []])
def test_unknown_or_empty_package_selections_do_not_infer_relationships(selection):
    revision, compensation, review = context(alternatives=True)
    review.packages = selection
    review.alternatives = selection
    result = reconcile_packages(revision, compensation, review)
    assert result["packages"] == result["alternatives"] == selection
    assert result["unassigned_employer_component_ids"] == ["base", "total-a", "total-b"]


@pytest.mark.parametrize("members", [None, []])
def test_unknown_and_explicitly_empty_members_are_distinct(members):
    revision, compensation, review = context()
    data = review.model_dump(mode="json")
    data["packages"][0]["members"] = members
    if members == []:
        data["packages"][0]["empty_members_evidence"] = quote()
    result = reconcile_packages(revision, compensation, PackageReview.model_validate(data))
    assert result["packages"][0]["member_checks"] == members
    assert result["unassigned_employer_component_ids"] == ["base"]


@pytest.mark.parametrize(
    "total,member,status,reason",
    [
        ({}, {"minimum": "100000", "maximum": "100000"}, "no_proven_individual_conflict", None),
        (
            {},
            {"minimum": "100000.000001", "maximum": None},
            "individual_lower_bound_exceeds_total_upper",
            None,
        ),
        ({}, {"minimum": None}, "unknown", "member_minimum_unknown"),
        ({"maximum": None}, {}, "unknown", "total_maximum_unknown"),
        (
            {"minimum": "0", "maximum": "0"},
            {"minimum": "0", "maximum": "0"},
            "no_proven_individual_conflict",
            None,
        ),
        ({}, {"currency": "USD"}, "not_comparable", "currency_mismatch"),
        ({}, {"currency": None}, "not_comparable", "currency_unknown"),
        ({}, {"tax_basis": "net"}, "not_comparable", "tax_basis_mismatch"),
        ({}, {"tax_basis": None}, "not_comparable", "tax_basis_unknown"),
        ({}, {"certainty": "target"}, "not_comparable", "certainty_mismatch"),
        ({}, {"certainty": None}, "not_comparable", "certainty_unknown"),
        ({}, {"reference_date": None}, "not_comparable", "reference_date_unknown"),
        ({}, {"reference_date": "2026-11"}, "not_comparable", "reference_date_mismatch"),
        (
            {"reference_date": None},
            {"reference_date": None},
            "not_comparable",
            "reference_date_unknown",
        ),
        ({"tax_basis": None}, {"tax_basis": None}, "not_comparable", "tax_basis_unknown"),
        ({}, {"period": "monthly"}, "not_comparable", "member_not_annualized"),
        ({"period": "monthly"}, {}, "not_comparable", "total_not_annualized"),
        ({}, {"period": "one_time"}, "not_comparable", "member_not_annualized"),
        ({}, {"kind": "signing_bonus"}, "not_comparable", "member_not_annualized"),
        ({}, {"unit": "shares", "currency": None}, "not_comparable", "member_not_annualized"),
    ],
)
def test_individual_checks_never_invent_comparability_or_round_bounds(
    total, member, status, reason
):
    with localcontext() as decimal_context:
        decimal_context.prec = 2
        result = check(total=total, member=member)
    assert result["status"] == status
    assert result["reasons"] == [] if reason is None else reason in result["reasons"]


def test_explicit_payment_counts_reuse_source_normalization_without_summing_members():
    result = check(
        member={
            "minimum": "9000",
            "maximum": "9000",
            "period": "monthly",
            "payments_per_year": {"count": 13, "source": quote()},
        }
    )
    assert result["status"] == "individual_lower_bound_exceeds_total_upper"
    # Two individually small components can collectively exceed a total; no consistency is claimed.
    revision, compensation, review = context()
    second = compensation.employer_components[1].model_copy(update={"id": "bonus", "kind": "bonus"})
    compensation.employer_components.append(second)
    review.compensation_review_hash = canonical_hash(compensation.model_dump(mode="json"))
    data = review.model_dump(mode="json")
    data["packages"][0]["members"].append(reference("bonus"))
    result = reconcile_packages(revision, compensation, PackageReview.model_validate(data))
    assert {item["status"] for item in result["packages"][0]["member_checks"]} == {
        "no_proven_individual_conflict"
    }


@pytest.mark.parametrize("target", ["package", "total", "member", "empty", "alternative"])
def test_every_relationship_quote_is_checked_even_when_amounts_are_not_comparable(target):
    revision, compensation, review = context(member={"currency": None}, alternatives=True)
    data = review.model_dump(mode="json")
    package = data["packages"][0]
    source = package["source"]
    if target == "total":
        source = package["total"]["source"]
    elif target == "member":
        source = package["members"][0]["source"]
    elif target == "empty":
        package["members"] = []
        package["empty_members_evidence"] = source = quote()
    elif target == "alternative":
        source = data["alternatives"][0]["source"]
    source["text"] = "PRIVATE_UNSUPPORTED"
    with pytest.raises(ConfigurationError, match="unsupported source evidence"):
        reconcile_packages(revision, compensation, PackageReview.model_validate(data))


@pytest.mark.parametrize(
    "target,component_id",
    [("total", "base"), ("total", "missing"), ("member", "total-b"), ("member", "missing")],
)
def test_all_references_require_the_correct_employer_kind(target, component_id):
    revision, compensation, review = context(alternatives=True)
    data = review.model_dump(mode="json")
    reference_data = (
        data["packages"][0]["total"] if target == "total" else data["packages"][0]["members"][0]
    )
    reference_data["component_id"] = component_id
    if target == "total":
        data["packages"][0]["members"] = None
    with pytest.raises(ConfigurationError, match="incompatible employer kind"):
        reconcile_packages(revision, compensation, PackageReview.model_validate(data))


def test_external_benchmarks_cannot_be_package_totals_or_members():
    revision, compensation, review = context()
    data = compensation.model_dump(mode="json")
    base = data["employer_components"][1].copy()
    del base["source"], base["payments_per_year"]
    base.update(
        id="market", publisher="Synthetic", reference="opaque reference", evidence_refs=["local"]
    )
    data["benchmarks"] = [base]
    compensation = CompensationReview.model_validate(data)
    review.compensation_review_hash = canonical_hash(compensation.model_dump(mode="json"))
    data = review.model_dump(mode="json")
    data["packages"][0]["members"][0]["component_id"] = "market"
    with pytest.raises(ConfigurationError):
        reconcile_packages(revision, compensation, PackageReview.model_validate(data))


@pytest.mark.parametrize("change", ["job", "revision", "fingerprint", "compensation", "reviewer"])
def test_binding_rejects_stale_source_or_any_changed_compensation_review(change):
    revision, compensation, review = context()
    if change == "job":
        review.job_id = "other"
    elif change == "revision":
        review.revision = 2
    elif change == "fingerprint":
        review.revision_fingerprint = "b" * 64
    elif change == "reviewer":
        compensation.reviewed_by = "different"
    else:
        compensation.employer_components[1].maximum = "90000"
    with pytest.raises(ConfigurationError, match="does not match"):
        reconcile_packages(revision, compensation, review)


@pytest.mark.parametrize(
    "change",
    [
        "package_id",
        "total",
        "member",
        "group_id",
        "group_member",
        "overlap",
        "unknown",
        "empty_missing",
        "empty_spurious",
        "approval",
    ],
)
def test_ambiguous_duplicate_unknown_or_self_approved_relationships_are_rejected(change):
    _, _, review = context(alternatives=True)
    data = review.model_dump(mode="json")
    first, second = data["packages"]
    if change == "package_id":
        second["id"] = first["id"]
    elif change == "total":
        second["total"] = first["total"]
    elif change == "member":
        first["members"] *= 2
    elif change == "group_id":
        data["alternatives"] *= 2
    elif change == "group_member":
        data["alternatives"][0]["package_ids"] = ["a", "a"]
    elif change == "overlap":
        data["alternatives"].append({"id": "other", "package_ids": ["a", "b"], "source": quote()})
    elif change == "unknown":
        data["alternatives"][0]["package_ids"] = ["a", "unknown"]
    elif change == "empty_missing":
        first["members"] = []
    elif change == "empty_spurious":
        first["empty_members_evidence"] = quote()
    else:
        data["selected_package_id"] = "b"
    with pytest.raises(ValidationError):
        PackageReview.model_validate(data)


def test_package_membership_budget_is_global_and_bounded():
    _, _, review = context()
    data = review.model_dump(mode="json")
    package = data["packages"][0]
    data["packages"] = [
        {
            **deepcopy(package),
            "id": f"p-{index}",
            "total": reference(f"total-{index}"),
            "members": [reference(f"member-{member}") for member in range(43)],
        }
        for index in range(3)
    ]
    with pytest.raises(ValidationError, match="128 package memberships"):
        PackageReview.model_validate(data)


def test_all_original_employer_evidence_is_validated_even_if_no_packages_are_selected():
    revision, compensation, review = context()
    compensation.employer_components[1].source.text = "PRIVATE_UNSUPPORTED"
    review.packages = None
    with pytest.raises(ConfigurationError, match="unsupported source evidence"):
        reconcile_packages(revision, compensation, review)


def test_reconciliation_hash_covers_relationships_and_provenance():
    revision, compensation, review = context(alternatives=True)
    original = reconcile_packages(revision, compensation, review)
    review.packages[0].label = "Reviewed label"
    changed = reconcile_packages(revision, compensation, review)
    assert original["review_hash"] != changed["review_hash"]
    assert original["reconciliation_hash"] != changed["reconciliation_hash"]
    assert original["compensation_assessment"] == changed["compensation_assessment"]
