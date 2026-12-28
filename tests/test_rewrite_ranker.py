import numpy as np
import pytest

pytest.importorskip("pyarrow")
from scripts.bench_rewrite_ranker import features, fit_ridge, predict


def test_features_identical_and_shifted_masks():
    mask = np.zeros((12, 24), dtype=bool)
    mask[3:9, 5:15] = True
    same = features(mask, mask, 1., 1.)
    shifted = features(mask, np.roll(mask, 3, axis=1), 1., 1.)
    assert same[0] == 1
    assert same[1] == 0
    assert shifted[0] < same[0]
    assert shifted[6] < same[6]


def test_features_reject_invalid_alignment_and_scale():
    a = np.zeros((2, 3), dtype=bool)
    with pytest.raises(ValueError):
        features(a, a[:, :2], 1., 1.)
    with pytest.raises(ValueError):
        features(a, a, 0., 1.)


def test_ridge_handles_constant_features():
    x = np.array([[0., 1.], [1., 1.], [2., 1.], [3., 1.]])
    y = np.array([0., 1., 2., 3.])
    p = predict(fit_ridge(x, y), x)
    assert np.all(np.diff(p) > 0)
    assert np.isfinite(p).all()
