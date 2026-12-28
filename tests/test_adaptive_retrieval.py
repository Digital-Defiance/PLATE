import numpy as np
import pytest

from scripts.adaptive_retrieval import select
from scripts.bench_adaptive_retrieval import calibrate
from scripts.bench_real_adaptive import coarse_word, fit_score, normalize_height
from scripts.font_shape_finder import CHARS


def test_expansion_uses_new_candidates_and_distinct_family_margin():
    ranking = np.array([0, 1, 2, 3, 4])
    families = ["a", "a", "b", "c", "d"]
    scores = np.array([.8, .79, .795, .95, .5])
    calls = []
    def batch(ids):
        calls.append(list(ids))
        return scores[ids]
    result, info = select(ranking, families, batch, {
        "stages": [2, 3, 4], "min_score": .7, "min_margin": .02})
    assert calls == [[0, 1], [2], [3]]
    assert result[0][0] == 3
    assert info["scored"] == 4


def test_fallback_exhausts_catalog_and_handles_missing_scores():
    ranking = np.arange(4)
    values = np.array([-np.inf, .2, .4, .3])
    result, info = select(ranking, list("abcd"), lambda ids: values[ids], {
        "stages": [1, 2], "min_score": .9, "min_margin": .1})
    assert result[0][0] == 2
    assert info["reason"] == "exhausted"
    assert info["scored"] == 4
    with pytest.raises(ValueError):
        select(ranking, list("abcd"), lambda ids: values[ids], {"stages": [2, 1]})


def test_calibration_uses_only_provided_rows():
    rankings = [np.arange(5)]
    scores = np.array([[.9, .8, .1, .2, .3]])
    policy = calibrate(rankings, scores, list("abcde"), .95)
    assert policy["stages"] == [50, 200, 500]


def test_crop_fit_and_compact_word():
    ink = np.zeros((80, 40), np.uint8)
    ink[10:70, 5:35] = 255
    query = normalize_height(ink)
    score, scale = fit_score(query, ink)
    assert score == pytest.approx(1)
    assert scale == pytest.approx(1)
    masks = np.zeros((len(CHARS), 72), np.uint8)
    masks[CHARS.index("A"), 12:60] = 15
    widths = np.zeros(len(CHARS), np.float32)
    widths[CHARS.index("A")] = .6
    assert coarse_word(masks, widths, "AA", 12, 6).shape[0] == 128
    assert coarse_word(masks, widths, "AB", 12, 6) is None
