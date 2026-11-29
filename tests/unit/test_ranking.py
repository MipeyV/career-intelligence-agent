from copy import deepcopy

import pytest

from career_intelligence.analysis.matching.ranking import rank_matching
from career_intelligence.analysis.matching.service import (
    DIMENSIONS,
    MatchingPolicy,
    MatchingReview,
    load_policy,
    matching_template,
)
from career_intelligence.config import load_configuration
from career_intelligence.shared.validation import ConfigurationError

SOURCE = "Synthetic Python responsibilities."


@pytest.fixture
def context(repository_root):
    profile = load_configuration(repository_root / "conf/settings.yml").profile
    data = load_policy(repository_root / "conf/matching.example.yml").model_dump()
    policy = MatchingPolicy.model_validate({**data, "minimum_coverage": 0.1})
    revisions = {
        key: {
            "job_id": key,
            "number": 1,
            "fingerprint": "a" * 64,
            "payload": {
                "title": "Engineer",
                "description": SOURCE,
                "location": None,
                "official_application_url": f"https://example.com/jobs?job_id={key}",
            },
        }
        for key in ("a", "b", "c")
    }
    return revisions, profile, policy


def review(context, job="a", *, dimensions=None, level=3, confidence=0.8):
    revisions, profile, policy = context
    values = dict.fromkeys(DIMENSIONS)
    for dimension in dimensions if dimensions is not None else ["technical_skills"]:
        values[dimension] = {
            "level": level,
            "confidence": confidence,
            "rationale": "Synthetic review",
            "source_evidence": [
                {
                    "text": SOURCE,
                    "evidence": {"field": "description", "start": 0, "end": len(SOURCE)},
                }
            ],
            "profile_refs": ["skills.0.name"],
            "gaps": [],
        }
    return MatchingReview.model_validate(
        {
            **matching_template(revisions[job], profile, policy),
            "reviewed_by": "synthetic-reviewer",
            "reviewed_on": "2026-11-29",
            "assessments": values,
        }
    )


def test_comparable_jobs_sort_by_published_score_with_competition_ties_and_stable_ids(context):
    reviews = [
        review(context, "a", level=2),
        review(context, "c", level=4, confidence=1),
        review(context, "b", level=4, confidence=0.5),
    ]
    result = rank_matching(*context, reviews)
    members = result["comparison_groups"][0]["members"]
    assert [(row["job_id"], row["rank_within_group"]) for row in members] == [
        ("b", 1),
        ("c", 1),
        ("a", 3),
    ]
    assert [row["assessment"]["overall_score"] for row in members] == [100, 100, 50]
    assert result["status"] == "complete" and result["ranked_count"] == 3
    assert members[0]["official_application_url"].endswith("job_id=b")
    reversed_result = rank_matching(*context, list(reversed(reviews)))
    assert [
        (row["job_id"], row["rank_within_group"])
        for row in reversed_result["comparison_groups"][0]["members"]
    ] == [("b", 1), ("c", 1), ("a", 3)]


def test_same_coverage_or_number_of_dimensions_does_not_make_different_bases_comparable(context):
    reviews = [
        review(context, "a", dimensions=["technical_skills"]),
        review(context, "b", dimensions=["academics"]),
        review(context, "c", dimensions=["technical_skills", "academics"]),
    ]
    result = rank_matching(*context, reviews)
    assert len(result["comparison_groups"]) == 3
    assert len({group["comparison_group_id"] for group in result["comparison_groups"]}) == 3
    assert all(len(group["members"]) == 1 for group in result["comparison_groups"])
    assert "rank" not in result and result["comparison_basis"] == "same_included_dimensions"


def test_low_confidence_changes_comparison_basis_but_zero_weight_does_not(context):
    context[2].weights["academics"] = 0
    first = review(context, "a", dimensions=["technical_skills"])
    second = review(context, "b", dimensions=["technical_skills", "academics"])
    third = review(context, "c", dimensions=["technical_skills", "domain"])
    third.assessments["domain"].confidence = 0.49
    result = rank_matching(*context, [first, second, third])
    assert len(result["comparison_groups"]) == 1
    assert result["comparison_groups"][0]["included_dimensions"] == ["technical_skills"]


def test_insufficient_coverage_and_unknown_compensation_stay_visible_without_a_rank(context):
    context[2].minimum_coverage = 0.8
    result = rank_matching(*context, [review(context, "a"), review(context, "b", dimensions=[])])
    assert result["status"] == "complete" and result["accepted_count"] == 2
    assert result["comparison_groups"] == [] and result["ranked_count"] == 0
    for row in result["unranked"]:
        assert row["assessment"]["overall_score"] is None and "rank_within_group" not in row
        assert row["assessment"]["dimensions"]["compensation"]["score"] is None


@pytest.mark.parametrize(
    "field,value,code",
    [
        ("profile_hash", "b" * 64, "stale_profile"),
        ("policy_hash", "b" * 64, "stale_policy"),
        ("revision", 2, "stale_revision"),
        ("revision_fingerprint", "b" * 64, "stale_revision"),
        ("job_id", "PRIVATE_UNKNOWN_JOB", "job_unavailable"),
    ],
)
def test_invalid_bindings_are_isolated_without_echoing_private_review_data(
    context, field, value, code
):
    bad = review(context, "b").model_copy(update={field: value})
    result = rank_matching(*context, [review(context, "a"), bad])
    assert result["status"] == "partial" and result["accepted_count"] == 1
    assert result["issues"] == [{"input_index": 1, "code": code}]
    assert "PRIVATE_UNKNOWN_JOB" not in str(result)


def test_duplicate_jobs_are_all_rejected_instead_of_choosing_the_most_favorable_review(context):
    first, second = review(context, "a", level=1), review(context, "a", level=4)
    second.profile_hash = "b" * 64
    result = rank_matching(*context, [first, review(context, "b"), second])
    assert result["issues"] == [
        {"input_index": 0, "code": "duplicate_job"},
        {"input_index": 2, "code": "duplicate_job"},
    ]
    assert (
        result["accepted_count"] == 1
        and result["comparison_groups"][0]["members"][0]["job_id"] == "b"
    )


def test_unreviewed_inputs_and_unsupported_evidence_never_contribute_scores(context):
    bad = review(context, "a")
    bad.assessments["technical_skills"].source_evidence[0].text = "PRIVATE_UNSUPPORTED"
    result = rank_matching(*context, [bad, None])
    assert result["status"] == "failed" and result["accepted_count"] == 0
    assert result["issues"] == [
        {"input_index": 0, "code": "assessment_rejected"},
        {"input_index": 1, "code": "invalid_review"},
    ]
    assert "PRIVATE_UNSUPPORTED" not in str(result)


def test_invalid_evidence_in_a_zero_weight_dimension_still_rejects_the_review(context):
    context[2].weights["academics"] = 0
    bad = review(context, dimensions=["technical_skills", "academics"])
    bad.assessments["academics"].profile_refs = ["languages"]
    result = rank_matching(*context, [bad])
    assert result["status"] == "failed" and result["issues"][0]["code"] == "assessment_rejected"


@pytest.mark.parametrize("size", [0, 65])
def test_batch_bounds_are_enforced_before_evaluation(context, size):
    with pytest.raises(ConfigurationError):
        rank_matching(*context, [None] * size)


def test_full_64_input_batch_is_bounded_and_every_invalid_input_is_reported(context):
    result = rank_matching(*context, [None] * 64)
    assert len(result["issues"]) == 64 and result["status"] == "failed"


def test_published_rounding_ties_are_explicit_instead_of_hidden_precision_tie_breaks(context):
    context[2].weights = dict.fromkeys(DIMENSIONS, 0)
    context[2].weights.update(technical_skills=1, academics=0.000000001)
    first = review(context, "a", dimensions=["technical_skills", "academics"])
    second = review(context, "b", dimensions=["technical_skills", "academics"])
    first.assessments["academics"].level = 0
    second.assessments["academics"].level = 4
    result = rank_matching(*context, [first, second])
    members = result["comparison_groups"][0]["members"]
    assert [row["rank_within_group"] for row in members] == [1, 1]
    assert result["rank_precision_decimals"] == 6


def test_repeated_ranking_is_reproducible_and_does_not_mutate_reviews_policy_or_revisions(context):
    reviews = [review(context, "b"), review(context, "a")]
    before = deepcopy(
        (
            context[0],
            context[1].model_dump(),
            context[2].model_dump(),
            [item.model_dump() for item in reviews],
        )
    )
    result = rank_matching(*context, reviews)
    assert rank_matching(*context, reviews) == result
    assert before == (
        context[0],
        context[1].model_dump(),
        context[2].model_dump(),
        [item.model_dump() for item in reviews],
    )
    reviews[0].reviewed_by = "Another synthetic reviewer"
    assert rank_matching(*context, reviews)["ranking_hash"] != result["ranking_hash"]
