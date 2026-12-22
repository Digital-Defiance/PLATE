import pytest

from scripts.score_real_substitution_review import summarize


def test_real_review_agreement_and_validation():
    key = {"packet": "p", "cases": {"001": {"candidates": [{"score": .8}, {"score": .6}, {"score": .7}]}}}
    vote = {"packet": "p", "id": "001", "reviewer": "r1", "choice": "A"}
    result = summarize(key, [vote, {**vote, "reviewer": "r2", "choice": "B"}])
    assert result["counts"] == {"selected_highest_fit": 1, "selected_other_fit": 1}
    assert result["agreement"] == 0
    with pytest.raises(ValueError):
        summarize(key, [vote, vote])
    with pytest.raises(ValueError):
        summarize(key, [{**vote, "packet": "wrong"}])
    assert summarize(key, [vote])["agreement"] is None
