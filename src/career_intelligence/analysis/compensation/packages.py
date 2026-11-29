"""Reviewed employer package relationships; no summation or alternative selection."""

from collections import Counter
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from career_intelligence.analysis.compensation.service import (
    CompensationReview,
    Text,
    assess_compensation,
)
from career_intelligence.shared.dates import exact_date
from career_intelligence.shared.evidence import SourceQuote, source_quote_matches
from career_intelligence.shared.hashing import canonical_hash
from career_intelligence.shared.validation import ConfigModel, ConfigurationError
from career_intelligence.shared.yaml import load_model

PACKAGE_VERSION = 1
Identifier = Annotated[str, Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=64)]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class PackageReference(ConfigModel):
    component_id: Identifier
    source: SourceQuote


class EmployerPackage(ConfigModel):
    id: Identifier
    label: Text
    source: SourceQuote
    total: PackageReference
    members: Annotated[list[PackageReference], Field(max_length=64)] | None
    empty_members_evidence: SourceQuote | None = None

    @model_validator(mode="after")
    def unique_members(self) -> Self:
        if (self.members == []) != (self.empty_members_evidence is not None):
            raise ValueError("only explicit empty package members need absence evidence")
        ids = [member.component_id for member in self.members or []]
        if len(set(ids)) != len(ids) or self.total.component_id in ids:
            raise ValueError("package members must be unique and distinct from the total")
        return self


class AlternativeGroup(ConfigModel):
    id: Identifier
    package_ids: Annotated[list[Identifier], Field(min_length=2, max_length=32)]
    source: SourceQuote


class PackageReview(ConfigModel):
    schema_version: Literal[1]
    job_id: Text
    revision: Annotated[int, Field(ge=1)]
    revision_fingerprint: Digest
    compensation_review_hash: Digest
    reviewed_by: Text
    reviewed_on: Text
    packages: Annotated[list[EmployerPackage], Field(max_length=32)] | None
    alternatives: Annotated[list[AlternativeGroup], Field(max_length=16)] | None

    @model_validator(mode="after")
    def bounded_relationships(self) -> Self:
        exact_date(self.reviewed_on)
        packages = self.packages or []
        ids = [package.id for package in packages]
        totals = [package.total.component_id for package in packages]
        if len(set(ids)) != len(ids) or len(set(totals)) != len(totals):
            raise ValueError("package IDs and disclosed total references must be unique")
        if sum(len(package.members or []) for package in packages) > 128:
            raise ValueError("at most 128 package memberships are supported")
        groups, grouped = set(), set()
        for group in self.alternatives or []:
            selected = set(group.package_ids)
            if (
                group.id in groups
                or len(selected) != len(group.package_ids)
                or not selected <= set(ids)
                or selected & grouped
            ):
                raise ValueError("alternative groups need unique, known, disjoint package IDs")
            groups.add(group.id)
            grouped.update(selected)
        return self


def package_template(revision: dict, compensation: CompensationReview) -> dict:
    assessment = assess_compensation(revision, compensation)
    return {
        "schema_version": 1,
        "job_id": assessment["job_id"],
        "revision": assessment["revision"],
        "revision_fingerprint": assessment["revision_fingerprint"],
        "compensation_review_hash": assessment["review_hash"],
        "reviewed_by": None,
        "reviewed_on": None,
        "packages": None,
        "alternatives": None,
    }


def load_package_review(path: Path) -> PackageReview:
    try:
        return load_model(path, PackageReview)
    except ConfigurationError:
        raise ConfigurationError(
            "Cannot load compensation package review; check readability, safe YAML, "
            "the 1 MiB limit and the package schema"
        ) from None


def _member_check(total: dict, member: dict) -> dict:
    reasons = []
    if total["annual_amount"] is None:
        reasons.append("total_not_annualized")
    if member["annual_amount"] is None:
        reasons.append("member_not_annualized")
    for field in ("currency", "tax_basis", "certainty", "reference_date"):
        left, right = total["component"][field], member["component"][field]
        if left is None or right is None:
            reasons.append(f"{field}_unknown")
        elif left != right:
            reasons.append(f"{field}_mismatch")
    result = {"component_id": member["component"]["id"]}
    if reasons:
        return {**result, "status": "not_comparable", "reasons": reasons}
    lower = member["annual_amount"]["minimum"]
    upper = total["annual_amount"]["maximum"]
    if lower is None:
        reasons.append("member_minimum_unknown")
    if upper is None:
        reasons.append("total_maximum_unknown")
    if reasons:
        return {**result, "status": "unknown", "reasons": reasons}
    status = (
        "individual_lower_bound_exceeds_total_upper"
        if Decimal(lower) > Decimal(upper)
        else "no_proven_individual_conflict"
    )
    return {**result, "status": status, "reasons": []}


def reconcile_packages(
    revision: dict, compensation: CompensationReview, review: PackageReview
) -> dict:
    """Validate all references/evidence and check each included member separately.

    Absence of individual conflicts does not prove consistency: there is no sum, exhaustive
    composition assertion, covariance model, profile comparison or selected alternative.
    """
    assessment = assess_compensation(revision, compensation)
    if (review.job_id, review.revision, review.revision_fingerprint) != (
        revision["job_id"],
        revision["number"],
        revision["fingerprint"],
    ) or review.compensation_review_hash != assessment["review_hash"]:
        raise ConfigurationError("Package review does not match the selected compensation review")
    employer = {item["component"]["id"]: item for item in assessment["employer_components"] or []}
    used, shared = set(), Counter()
    reports = None if review.packages is None else []

    def validate_quote(quote):
        if not source_quote_matches(quote, revision["payload"]):
            raise ConfigurationError("Package review contains unsupported source evidence")

    def resolve(reference, *, total):
        validate_quote(reference.source)
        item = employer.get(reference.component_id)
        if item is None or (item["component"]["kind"] == "total_compensation") != total:
            raise ConfigurationError(
                "Package reference has an unknown or incompatible employer kind"
            )
        used.add(reference.component_id)
        return item

    for package in review.packages or []:
        validate_quote(package.source)
        total = resolve(package.total, total=True)
        if package.empty_members_evidence is not None:
            validate_quote(package.empty_members_evidence)
        checks = None if package.members is None else []
        for reference in package.members or []:
            member = resolve(reference, total=False)
            shared[reference.component_id] += 1
            checks.append(_member_check(total, member))
        reports.append({"package": package.model_dump(mode="json"), "member_checks": checks})
    for group in review.alternatives or []:
        validate_quote(group.source)
    result = {
        "schema_version": 1,
        "package_version": PACKAGE_VERSION,
        "scope": "reviewed_employer_package_relationships_only",
        "job_id": review.job_id,
        "revision": review.revision,
        "revision_fingerprint": review.revision_fingerprint,
        "reviewed_by": review.reviewed_by,
        "reviewed_on": review.reviewed_on,
        "review_hash": canonical_hash(review.model_dump(mode="json")),
        "packages": reports,
        "alternatives": [group.model_dump(mode="json") for group in review.alternatives]
        if review.alternatives is not None
        else None,
        "shared_member_ids": sorted(key for key, count in shared.items() if count > 1),
        "unassigned_employer_component_ids": sorted(set(employer) - used),
        "compensation_assessment": assessment,
    }
    return {**result, "reconciliation_hash": canonical_hash(result)}
