from types import SimpleNamespace

import numpy as np
import pytest

from plate.masks import Mask
from plate.stages.gradient import _axis_u_per_band


@pytest.mark.parametrize("kind", ["linear", "radial"])
def test_band_axis_matches_full_canvas_with_clipped_masks(kind, monkeypatch):
    height, width = 17, 23
    rng = np.random.default_rng(42)
    masks = [Mask(rng.random((7, 9)) > .3, y, x)
             for y, x in [(-2, -3), (3, 5), (14, 19)]]
    members = [SimpleNamespace(id=i, vis=mask) for i, mask in enumerate(masks)]
    grad = SimpleNamespace(kind=kind, start=(2., 4.), end=(19., 13.), center=(8., 6.), radius=7.)
    expected = {}
    for band in members:
        ys, xs = np.nonzero(band.vis.to_full((height, width)))
        if kind == "linear":
            dx, dy = 17., 9.
            values = ((xs - 2.) * dx + (ys - 4.) * dy) / (dx * dx + dy * dy)
        else:
            values = np.hypot(xs - 8., ys - 6.) / 7.
        expected[band.id] = float(values.mean())

    def no_full_canvas(*args):
        raise AssertionError("Band evaluation should not allocate a full canvas")

    monkeypatch.setattr(Mask, "to_full", no_full_canvas)
    actual = _axis_u_per_band(members, grad, None, height, width)
    for key in expected:
        assert actual[key] == pytest.approx(expected[key], abs=1e-12)
