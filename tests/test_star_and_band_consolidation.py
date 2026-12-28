"""Unit tests for regular star primitive snapping and navy-safe gradient band consolidation."""
from __future__ import annotations

import numpy as np

from plate.config import Config
from plate.geometry import Prim, raster_prim
from plate.masks import Mask
from plate.scene import Loaded, Shape
from plate.stages.gradient import _consolidate_nondark_bands
from plate.stages.primitives import snap


def _star_mask(shape: tuple[int, int], cx: float, cy: float, ro: float, ri: float, n: int = 5, phi: float = -np.pi / 2) -> Mask:
    thetas = phi + np.arange(2 * n) * (np.pi / n)
    radii = np.where(np.arange(2 * n) % 2 == 0, ro, ri)
    pts = np.c_[cx + radii * np.cos(thetas), cy + radii * np.sin(thetas)]
    return Mask.from_full(raster_prim(Prim("polygon", pts=pts), shape))


def test_snap_detects_regular_5_and_6_point_stars() -> None:
    cfg = Config()
    for n in (5, 6):
        mask = _star_mask((160, 160), 80.0, 80.0, 55.0, 23.0, n=n)
        pr = snap(mask, cfg)
        assert pr is not None
        assert pr.kind == "polygon"
        assert pr.pts is not None and len(pr.pts) == 2 * n
        # All outer radii and all inner radii should be tightly symmetric.
        c = pr.pts.mean(axis=0)
        radii = np.hypot(pr.pts[:, 0] - c[0], pr.pts[:, 1] - c[1])
        radii.sort()
        assert float(np.std(radii[:n])) < 1.0
        assert float(np.std(radii[n:])) < 1.0


def test_consolidate_nondark_bands_merges_cyan_and_protects_navy_outline() -> None:
    H, W = 320, 320
    rgb = np.full((H, W, 3), 255, dtype=np.uint8)
    # Smooth horizontal cyan gradient across [40..120) split into 2 adjacent bands
    for x in range(40, 120):
        t = (x - 40) / 79.0
        rgb[100:160, x] = (
            int(round(20 + 10 * t)),
            int(round(90 + 40 * t)),
            int(round(140 + 40 * t)),
        )
    # Dark navy outline directly touching on the left [30..40)
    rgb[100:160, 30:40] = (14, 27, 69)

    m_navy = np.zeros((H, W), bool)
    m_navy[100:160, 30:40] = True
    m_left = np.zeros((H, W), bool)
    m_left[100:160, 40:80] = True
    m_right = np.zeros((H, W), bool)
    m_right[100:160, 80:120] = True

    s_navy = Shape(id=0, color=(14, 27, 69), vis=Mask.from_full(m_navy), full=Mask.from_full(m_navy))
    s_left = Shape(id=1, color=(22, 100, 150), vis=Mask.from_full(m_left), full=Mask.from_full(m_left))
    s_right = Shape(id=2, color=(28, 120, 170), vis=Mask.from_full(m_right), full=Mask.from_full(m_right))

    img = Loaded(rgb=rgb, alpha=np.full((H, W), 255, dtype=np.uint8), orig_size=(W, H), scale=1.0)
    out = _consolidate_nondark_bands([s_navy, s_left, s_right], img, Config())
    assert len(out) == 2
    navy_out = [s for s in out if s.color == (14, 27, 69)]
    grad_out = [s for s in out if s.grad is not None]
    assert len(navy_out) == 1 and navy_out[0].vis.area == 600
    assert len(grad_out) == 1 and grad_out[0].vis.area == 4800
