import pytest

from scripts.score_commons_wordmark_review import summarize


def test_review_maps_blinded_choices_and_separates_controls():
    key = {"packet": "p", "cases": {
        "001": {"candidates": [{"method": "glyph_equal_cost", "key": "x"},
                               {"method": "combined", "key": "y"}]},
        "002": {"candidates": [{"method": "combined", "key": "z"},
                               {"method": "glyph_equal_cost", "key": "z"}]},
    }}
    votes = [{"packet": "p", "id": "001", "reviewer": "one", "choice": "B"},
             {"packet": "p", "id": "001", "reviewer": "two", "choice": "B"},
             {"packet": "p", "id": "002", "reviewer": "one", "choice": "A"}]
    result = summarize(key, votes)
    assert result["counts"] == {"combined": 2, "identical_candidate_selected": 1}
    assert result["agreement"] == 1
    with pytest.raises(ValueError, match="Duplicate"):
        summarize(key, votes + votes[:1])
    with pytest.raises(ValueError, match="Invalid vote"):
        summarize(key, [{**votes[0], "packet": "other"}])


def test_review_supports_named_fallback_methods():
    key = {"packet": "p", "methods": ["baseline", "fallback"], "cases": {
        "001": {"candidates": [{"method": "baseline", "key": "a"},
                               {"method": "fallback", "key": "b"}]}}}
    vote = {"packet": "p", "id": "001", "reviewer": "one", "choice": "B"}
    assert summarize(key, [vote])["counts"] == {"fallback": 1}
