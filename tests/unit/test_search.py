import pytest

from career_intelligence.shared.search import word_matcher


@pytest.mark.parametrize(
    "query,value,match",
    [
        ("engineer research", "Research, senior Engineer · Paris", 1),
        ("ingenieur etudes", "Ingénieur ÉTUDES", 1),
        ("research missing", "Research Engineer", 0),
        ("enginer", "Engineer", 0),
        ("ML", "Machine Learning", 0),
        ("C++", "C++ Engineer", 1),
        ("C++", "C Engineer", 0),
        ("C#", "C++ Engineer", 0),
        ("100%", "100 Engineer", 0),
        ("%_", "title %_", 1),
        ("%_", "title _", 0),
        ("   ", "Any record", 1),
    ],
)
def test_word_search_is_bounded_lexical_matching_not_semantics(query, value, match):
    assert word_matcher(query)(value) == match
