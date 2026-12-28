import pytest

from scripts.bench_fontid_ocr_errors import ABSTAIN, ranked_result, threshold_for, transcriptions


def test_transcriptions_are_distinct_and_deterministic():
    assert transcriptions("Harbor") == {"correct": "Harbor", "substitution": "Harb0r", "deletion": "Harbr"}
    assert len(set(transcriptions("Ledger").values())) == 3


def test_missing_font_and_unscored_winner_abstain():
    result = ranked_result([1, 2, 3], {2: .8, 3: .5}, 9)
    assert result["rank"] is None
    assert result["score"] == ABSTAIN
    result = ranked_result([1, 2, 3], {1: .4, 2: .8, 3: .5}, 2)
    assert result["correct"] and result["margin"] == pytest.approx(.3)


def test_threshold_respects_missing_family_false_accept():
    rows = [{"catalog_present": True, "correct": True, "score": .9},
            {"catalog_present": False, "correct": False, "score": .8}]
    assert threshold_for(rows, "score", 0) == .9
    with pytest.raises(ValueError):
        threshold_for(rows[:1], "score", .05)
