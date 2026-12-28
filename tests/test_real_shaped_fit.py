import numpy as np
import pytest

from scripts.bench_real_adaptive import fit_score
from scripts.bench_real_shaped_fit import fixed_iou, shaped_scale, tracking_estimate


class FakeShaper:
    def cap_height(self, axes):
        return .7

    def width(self, text, axes):
        return 1.4


def test_fixed_scale_iou_matches_fitted_scale():
    query = np.zeros((64, 100), np.uint8)
    query[8:56, 10:90] = 255
    candidate = np.zeros((128, 120), np.uint8)
    candidate[16:112, 12:108] = 255
    score, scale = fit_score(query, candidate)
    assert fixed_iou(query, candidate, scale) == pytest.approx(score)


def test_shaped_scale_uses_advances_per_cap_height():
    query = np.zeros((64, 100), np.uint8)
    assert shaped_scale(query, FakeShaper(), "ABC", {}) == pytest.approx(.8)
    query = np.zeros((64, 200), np.uint8)
    assert shaped_scale(query, FakeShaper(), "ABC", {}) == pytest.approx(1.25)


def test_tracking_estimate_is_bounded_and_handles_one_glyph():
    query = np.zeros((64, 100), np.uint8)
    candidate = np.zeros((64, 80), np.uint8)
    assert tracking_estimate(query, np.zeros((64, 1), np.uint8), .7, 5) == pytest.approx(.08)
    assert tracking_estimate(query, candidate, .7, 5) == pytest.approx(.0546875)
    assert tracking_estimate(query, candidate, .7, 1) == 0
