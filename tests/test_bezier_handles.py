"""Curve fitting never produces handles longer than the points it fits."""
import numpy as np

from plate import bezier


def _length(P):
    return float(np.linalg.norm(np.diff(np.asarray(P, float), axis=0), axis=1).sum())


def test_three_point_fit_does_not_blow_up_into_a_long_loop():
    """A few nearly collinear points with opposing end tangents made the least-squares
    handles hundreds of times the polyline's length: a hairline loop drawn far outside
    the shape (seen as a thin red line across the Lantern logo)."""
    P = np.array([[-0.072, 0.109], [-0.103, 0.283], [-1.773, 1.112]])
    t1, t2 = np.array([-0.4399, -0.898]), np.array([0.4357, 0.9001])
    for c in bezier.fit_open(P, 0.1, t1, t2):
        assert np.linalg.norm(c[1] - c[0]) <= _length(P) + 1e-9
        assert np.linalg.norm(c[2] - c[3]) <= _length(P) + 1e-9


def test_random_short_polylines_keep_handles_within_their_length():
    rng = np.random.default_rng(1)
    for _ in range(3000):
        P = np.cumsum(rng.normal(0, 1, (int(rng.integers(3, 7)), 2)), axis=0)
        t1 = bezier._norm(rng.normal(0, 1, 2))
        t2 = bezier._norm(rng.normal(0, 1, 2))
        for c in bezier.fit_open(P, 0.1, t1, t2):
            assert max(np.linalg.norm(c[1] - c[0]), np.linalg.norm(c[2] - c[3])) <= _length(P) + 1e-9
