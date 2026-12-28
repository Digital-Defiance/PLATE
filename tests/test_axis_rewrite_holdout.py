import pytest

from scripts.bench_axis_rewrite_holdout import (
    PHRASES,
    UNSEEN_PHRASES,
    evaluate,
    summarize,
)


def test_unseen_phrase_set_is_valid_and_disjoint():
    assert len(UNSEEN_PHRASES) == 8
    assert set(UNSEEN_PHRASES).isdisjoint(PHRASES)
    assert all(text.isascii() and text.replace(" ", "").isalpha()
               for pair in UNSEEN_PHRASES for text in pair)
    with pytest.raises(ValueError, match="Phrase set"):
        evaluate(None, None, None, phrases=[])


def test_paired_axis_summary_and_wins():
    rows = [
        {"pixel_baseline": {"original_iou": .5, "rewrite_iou": .4, "rewrite_width_error": .1},
         "axis_tuned": {"original_iou": .6, "rewrite_iou": .5, "rewrite_width_error": .08}},
        {"pixel_baseline": {"original_iou": .6, "rewrite_iou": .5, "rewrite_width_error": .1},
         "axis_tuned": {"original_iou": .7, "rewrite_iou": .4, "rewrite_width_error": .09}},
    ]
    result = summarize(rows)
    assert result["methods"]["axis_tuned"]["original_iou"] == pytest.approx(.65)
    assert result["axis_minus_pixel_rewrite_iou"] == pytest.approx(0.)
    assert (result["axis_wins"], result["axis_losses"], result["ties"]) == (1, 1, 0)


def test_summary_requires_cases():
    with pytest.raises(ValueError, match="No held-out"):
        summarize([])
