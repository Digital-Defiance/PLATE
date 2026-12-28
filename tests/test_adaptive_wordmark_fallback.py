import pytest

from scripts.evaluate_adaptive_wordmark_fallback import evaluate, index_cases


def test_fallback_retains_baseline_and_counts_new_faces():
    old = {"text": "word", "methods": {"combined": [{"key": "a", "score": .4}]}}
    new = {"text": "word", "methods": {"combined": [{"key": "b", "score": .3}]}}
    result = evaluate(index_cases([old]), index_cases([new]), .5)
    assert result["triggered"] == 1
    assert result["rows"][0]["winner"] == "a"
    assert result["mean_gain"] == 0
    assert result["additional_browser_faces"] == 1
    assert evaluate(index_cases([old]), {}, .4)["triggered"] == 0
    with pytest.raises(ValueError, match="Missing expanded"):
        evaluate(index_cases([old]), {}, .5)
    with pytest.raises(ValueError, match="Duplicate"):
        index_cases([old, old])
