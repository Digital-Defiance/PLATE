"""Tests for chromatic-accent preservation in photo-like k-means palettes."""
from __future__ import annotations

import numpy as np

from plate.stages.segment import _preserve_chromatic_accents


def test_preserve_chromatic_accents_rescues_small_vivid_cluster():
    # OpenCV float32 Lab: L in [0,100], a/b in [-127,127].
    rng = np.random.default_rng(7)
    neutrals = np.vstack([
        rng.normal([92, 0, 0], 1.5, (400, 3)),
        rng.normal([70, 1, -1], 1.5, (250, 3)),
        rng.normal([45, 0, 2], 1.5, (250, 3)),
        rng.normal([22, -1, 1], 1.5, (250, 3)),
        rng.normal([20, 0, 0], 1.5, (250, 3)),
    ]).astype(np.float32)
    vivid_cyan = rng.normal([80, -45, -20], 2.0, (40, 3)).astype(np.float32)
    data = np.vstack([neutrals, vivid_cyan])
    labels = np.array([0] * 400 + [1] * 250 + [2] * 250 + [3] * 250 + [4] * 290, dtype=np.int32)
    centers = np.array([
        [92, 0, 0],
        [70, 1, -1],
        [45, 0, 2],
        [22, -1, 1],
        [20, 0, 0],
    ], dtype=np.float32)

    out = _preserve_chromatic_accents(data, labels, centers, max_colors=5)
    assert out.shape == centers.shape
    dists = np.linalg.norm(out - np.array([80, -45, -20], dtype=np.float32), axis=1)
    assert float(dists.min()) < 6.0, f"expected vivid cyan preserved, min dE={dists.min():.2f}"


def test_preserve_chromatic_accents_noop_when_already_represented():
    data = np.vstack([
        np.full((200, 3), [90, 0, 0], np.float32),
        np.full((200, 3), [70, -45, -20], np.float32),
        np.full((200, 3), [40, 0, 0], np.float32),
        np.full((200, 3), [15, 0, 0], np.float32),
    ])
    labels = np.repeat(np.arange(4, dtype=np.int32), 200)
    centers = np.array([[90, 0, 0], [70, -45, -20], [40, 0, 0], [15, 0, 0]], dtype=np.float32)
    out = _preserve_chromatic_accents(data, labels, centers, max_colors=4)
    assert np.allclose(out, centers)
