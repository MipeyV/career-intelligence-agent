"""Read-only alignment of reviewed employer totals with configured candidate goals."""

from decimal import Decimal
from pathlib import Path
from typing import Literal

from career_intelligence.analysis.compensation.service import (
    CompensationReview,
    Text,
    assess_compensation,
)
from career_intelligence.config import CandidateProfile, profile_hash
from career_intelligence.shared.hashing import canonical_hash
from career_intelligence.shared.validation import ConfigModel, ConfigurationError
from career_intelligence.shared.yaml import load_model

COMPARISON_VERSION = 1


class CompensationComparisonPolicy(ConfigModel):
    schema_version: Literal[1]
    policy_version: Text
    tax_basis: Literal["gross", "net"] | None
    total_certainty: Literal["guaranteed", "variable", "target"] | None


def load_comparison_policy(path: Path) -> CompensationComparisonPolicy:
    try:
        return load_model(path, CompensationComparisonPolicy)
    except ConfigurationError:
        raise ConfigurationError(
            "Cannot load compensation comparison policy; check readability, safe YAML, "
            "the 1 MiB limit and the comparison schema"
        ) from None


def _alignment(annual, threshold, reasons):
    if threshold is None:
        return {"status": "threshold_unknown", "reasons": ["threshold_unknown"]}
    if reasons:
        return {"status": "not_comparable", "reasons": reasons}
    goal = Decimal(threshold)
    low = Decimal(annual["minimum"]) if annual["minimum"] is not None else None
    high = Decimal(annual["maximum"]) if annual["maximum"] is not None else None
    if low is not None and low >= goal:
        status = "meets"
    elif high is not None and high < goal:
        status = "below"
    elif low is not None and high is not None:
        status = "overlaps"
    else:
        status = "uncertain"
    return {"status": status, "reasons": [] if status != "uncertain" else ["open_bound"]}


def compare_compensation(
    revision: dict,
    review: CompensationReview,
    profile: CandidateProfile,
    policy: CompensationComparisonPolicy,
) -> dict:
    """Compare each explicit total separately, without excluding or merging jobs."""
    assessment = assess_compensation(revision, review)
    preferences = profile.preferences.compensation
    goals = {
        "currency": preferences.currency,
        "target_annual_total": format(Decimal(str(preferences.target_annual_total)), "f")
        if preferences.target_annual_total is not None
        else None,
        "fallback_annual_total": format(Decimal(str(preferences.fallback_annual_total)), "f")
        if preferences.fallback_annual_total is not None
        else None,
        "tax_basis": policy.tax_basis,
        "total_certainty": policy.total_certainty,
    }
    totals, excluded = [], []
    for item in assessment["employer_components"] or []:
        component = item["component"]
        if component["kind"] != "total_compensation":
            excluded.append({"component_id": component["id"], "reason": "not_disclosed_total"})
            continue
        reasons = list(item["normalization_reasons"])
        if component["currency"] is None:
            reasons.append("currency_unknown")
        elif component["currency"] != preferences.currency:
            reasons.append("currency_mismatch_fx_unavailable")
        for source_field, required, prefix in (
            ("tax_basis", policy.tax_basis, "tax_basis"),
            ("certainty", policy.total_certainty, "certainty"),
        ):
            if required is None:
                reasons.append(f"comparison_{prefix}_unknown")
            elif component[source_field] is None:
                reasons.append(f"disclosed_{prefix}_unknown")
            elif component[source_field] != required:
                reasons.append(f"{prefix}_mismatch")
        reasons = list(dict.fromkeys(reasons))
        totals.append(
            {
                "component_id": component["id"],
                "origin": "employer_disclosed",
                "annual_amount": item["annual_amount"],
                "comparability_reasons": reasons,
                "target": _alignment(item["annual_amount"], goals["target_annual_total"], reasons),
                "fallback": _alignment(
                    item["annual_amount"], goals["fallback_annual_total"], reasons
                ),
            }
        )
    result = {
        "schema_version": 1,
        "comparison_version": COMPARISON_VERSION,
        "scope": "reviewed_employer_totals_only",
        "summary": "no_disclosed_total"
        if not totals
        else "single_disclosed_total"
        if len(totals) == 1
        else "multiple_disclosed_totals_require_review",
        "job_id": review.job_id,
        "revision": review.revision,
        "revision_fingerprint": review.revision_fingerprint,
        "profile_hash": profile_hash(profile),
        "policy_hash": canonical_hash(policy.model_dump(mode="json")),
        "comparison_policy": policy.model_dump(mode="json"),
        "goals": goals,
        "totals": totals,
        "excluded_employer_components": excluded,
        "compensation_assessment": assessment,
    }
    return {**result, "comparison_hash": canonical_hash(result)}
