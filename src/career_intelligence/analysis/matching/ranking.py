"""Deterministic comparison of current, locally reviewed matching assessments."""

from collections import Counter

from career_intelligence.analysis.matching.service import (
    DIMENSIONS,
    MatchingPolicy,
    MatchingReview,
    assess_matching,
    policy_hash,
)
from career_intelligence.config import CandidateProfile, profile_hash
from career_intelligence.shared.hashing import canonical_hash
from career_intelligence.shared.validation import ConfigurationError

MAX_RANKING_REVIEWS = 64
RANKING_VERSION = 1


def rank_matching(
    revisions: dict[str, dict],
    profile: CandidateProfile,
    policy: MatchingPolicy,
    reviews: list[MatchingReview | None],
) -> dict:
    """Recompute each score, keeping failures and incomparable/unknown rows visible.

    Callers supply current revisions from one read snapshot. None marks an input
    that could not be loaded as a reviewed document; issues expose indices only.
    No model outputs, precomputed scores, storage operations or network are used.
    """
    if not 1 <= len(reviews) <= MAX_RANKING_REVIEWS:
        raise ConfigurationError("Ranking requires between 1 and 64 reviewed documents")
    current_profile_hash, current_policy_hash = profile_hash(profile), policy_hash(policy)
    counts = Counter(review.job_id for review in reviews if review is not None)
    groups, unranked, issues = {}, [], []
    for index, review in enumerate(reviews):
        code = None
        selected = revisions.get(review.job_id) if review is not None else None
        if review is None:
            code = "invalid_review"
        elif counts[review.job_id] > 1:
            code = "duplicate_job"
        elif review.profile_hash != current_profile_hash:
            code = "stale_profile"
        elif review.policy_hash != current_policy_hash:
            code = "stale_policy"
        elif selected is None:
            code = "job_unavailable"
        elif (review.job_id, review.revision, review.revision_fingerprint) != (
            selected["job_id"],
            selected["number"],
            selected["fingerprint"],
        ):
            code = "stale_revision"
        if code is not None:
            issues.append({"input_index": index, "code": code})
            continue
        try:
            report = assess_matching(selected, profile, policy, review)
        except ConfigurationError:
            issues.append({"input_index": index, "code": "assessment_rejected"})
            continue
        item = {
            "input_index": index,
            "job_id": review.job_id,
            "title": selected["payload"].get("title"),
            "location": selected["payload"].get("location"),
            "official_application_url": selected["payload"].get("official_application_url"),
            "assessment": report,
        }
        if report["overall_score"] is None:
            unranked.append(item)
            continue
        dimensions = tuple(
            key for key in DIMENSIONS if report["dimensions"][key]["status"] == "included"
        )
        groups.setdefault(dimensions, []).append(item)
    comparisons = []
    for dimensions, members in sorted(groups.items()):
        # Published scores use six decimal places. Equal published scores share
        # a competition rank, avoiding hidden precision or confidence tie-breaks.
        members.sort(key=lambda item: (-item["assessment"]["overall_score"], item["job_id"]))
        previous, rank = None, 0
        for position, item in enumerate(members, start=1):
            score = item["assessment"]["overall_score"]
            if score != previous:
                rank = position
            item["rank_within_group"] = rank
            previous = score
        comparisons.append(
            {
                "comparison_group_id": canonical_hash(
                    {
                        "profile": current_profile_hash,
                        "policy": current_policy_hash,
                        "dimensions": dimensions,
                    }
                ),
                "included_dimensions": list(dimensions),
                "coverage": members[0]["assessment"]["coverage"],
                "members": members,
            }
        )
    accepted = sum(len(group["members"]) for group in comparisons) + len(unranked)
    status = "complete" if not issues else "partial" if accepted else "failed"
    result = {
        "schema_version": 1,
        "ranking_version": RANKING_VERSION,
        "scope": "selected_reviewed_opportunities_only",
        "score_meaning": "configured_fit_not_hiring_probability",
        "comparison_basis": "same_included_dimensions",
        "rank_precision_decimals": 6,
        "tie_policy": "competition_rank_then_job_id_display_order",
        "profile_hash": current_profile_hash,
        "policy_hash": current_policy_hash,
        "status": status,
        "input_count": len(reviews),
        "accepted_count": accepted,
        "ranked_count": accepted - len(unranked),
        "comparison_groups": comparisons,
        "unranked": sorted(unranked, key=lambda item: item["job_id"]),
        "issues": issues,
    }
    return {**result, "ranking_hash": canonical_hash(result)}
