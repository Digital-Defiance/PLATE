"""Tests for sub-run straight-segment snapping on closed loops (straighten=True)."""
from __future__ import annotations

import numpy as np

from plate.bezier import _find_straight_runs, contour_to_beziers, is_flat


def _stadium_contour(w: float = 120.0, h: float = 50.0, n_arc: int = 40) -> np.ndarray:
    """Closed stadium (chain-link outer silhouette) with zero sharp corners."""
    r = h / 2.0
    cx_l, cx_r = r, w - r
    ang_r = np.linspace(-np.pi / 2, np.pi / 2, n_arc, endpoint=False)
    ang_l = np.linspace(np.pi / 2, 3 * np.pi / 2, n_arc, endpoint=False)
    right = np.c_[cx_r + r * np.cos(ang_r), r + r * np.sin(ang_r)]
    left = np.c_[cx_l + r * np.cos(ang_l), r + r * np.sin(ang_l)]
    top = np.c_[np.linspace(cx_l, cx_r, 70, endpoint=False), np.zeros(70)]
    bot = np.c_[np.linspace(cx_r, cx_l, 70, endpoint=False), np.full(70, h)]
    return np.vstack([top, right, bot, left])


def test_find_straight_runs_detects_exact_line_of_min_length() -> None:
    pts = np.c_[np.linspace(0.0, 24.0, 25), np.full(25, 10.0)]
    runs = _find_straight_runs(pts, min_len=24.0, max_dev=0.28)
    assert len(runs) == 1
    i, j, p0, p1 = runs[0]
    assert i == 0 and j == 24
    assert np.allclose(p0, [0.0, 10.0], atol=1e-6)
    assert np.allclose(p1, [24.0, 10.0], atol=1e-6)


def test_find_straight_runs_rejects_circle_arc() -> None:
    # Circle of radius 100px must NOT produce straight line runs.
    ang = np.linspace(0, 2 * np.pi, 628, endpoint=False)
    circle = np.c_[100.0 * np.cos(ang), 100.0 * np.sin(ang)]
    assert _find_straight_runs(circle, min_len=24.0, max_dev=0.28) == []


def test_stadium_contour_straighten_emits_exact_horizontal_lines() -> None:
    P = _stadium_contour(w=140.0, h=50.0)
    # Add tiny realistic sub-pixel wobble to straight bars.
    rng = np.random.default_rng(0)
    P_noisy = P + rng.normal(0.0, 0.06, size=P.shape)

    start, curves = contour_to_beziers(P_noisy, tol=0.8, corner_deg=28.0, smooth_px=1.0, straighten=True)
    flat_lines = [c for c in curves if is_flat(c, tol=0.05) and np.linalg.norm(c[3] - c[0]) >= 24.0]
    assert len(flat_lines) == 2, f"expected 2 straight stadium bars, got {len(flat_lines)}"
    # Verify closed loop continuity
    assert np.linalg.norm(curves[-1][3] - start) < 1e-6
    for a, b in zip(curves, curves[1:]):
        assert np.linalg.norm(a[3] - b[0]) < 1e-6

    # Default straighten=False remains untouched (zero exact-line snapping enforced).
    s0, c0 = contour_to_beziers(P_noisy, tol=0.8, corner_deg=28.0, smooth_px=0.0, straighten=False)
    assert np.linalg.norm(c0[-1][3] - s0) < 1e-6
