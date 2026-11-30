"""Strict explicit retention policy inputs; no inferred timezone or age."""

import pytest

from career_intelligence.shared.cache_retention import CachePruneRequest


@pytest.mark.parametrize(
    "before",
    [
        "2026",
        "2026-01-01",
        "2026-01-01T00:00:00",
        "2026-01-01 00:00:00Z",
        "2026-02-30T00:00:00Z",
        "2026-01-01T00:00:00+25:00",
        "2026-01-01T00:00:00+00:60",
        "2026-01-01T00:00:00-00:00",
        "2026-01-01T00:00:00.1234567Z",
        "0001-01-01T00:00:00+01:00",
        None,
        123,
    ],
)
def test_cutoff_requires_exact_valid_timezone_instant(before):
    with pytest.raises(ValueError):
        CachePruneRequest(before=before)


@pytest.mark.parametrize(
    "options",
    [
        {"batch_size": 0},
        {"batch_size": 1001},
        {"batch_size": True},
        {"batch_size": 1.0},
        {"apply": 1},
        {"after_key": "A" * 64},
    ],
)
def test_batch_cursor_and_apply_are_strict(options):
    with pytest.raises(ValueError):
        CachePruneRequest(before="2026-01-01T00:00:00Z", **options)


def test_offsets_are_normalized_to_utc_and_apply_defaults_false():
    value = CachePruneRequest(before="2026-01-01T03:04:05.123456+02:00")
    assert value.before == "2026-01-01T01:04:05.123456+00:00"
    assert value.apply is False and value.batch_size == 100 and value.after_key is None
