"""Background knockout: background-coloured holes inside the artwork become transparent.

With ``remove_background``, the background also shows through letter counters, the
eye of a ring and other small enclosed gaps; dropping only the outer background
shape left those painted in, along with stray background-coloured specks at letter
corners. This stage runs right after segmentation and turns them into transparency,
the way an alpha channel would, so later stages cut real holes.

A background-coloured region is knocked out only when it is plainly a hole:

* nothing else is drawn inside it (a white ballot card with a star on it, or a cream
  stripe around a badge's disc, is artwork of that colour and stays painted), and
* only a thin wall of art separates it from background already known, no thicker
  than 1.5x the region's own width. Counters inside a letter's stroke pass; cream
  letters on a dark sign or white dots on a wide disc sit deep inside thicker art
  and stay. Holes are taken from the outside in, so a counter inside a letter inside
  a ring that opens onto the background is reached too.

Nothing happens unless the background is a flat matte: one region on most of the
image border that, filled, covers most of the canvas, with its pixels close to its
colour (not a gradient that a later stage splits up).
"""
from __future__ import annotations

import numpy as np
from scipy import ndimage as ndi

from ..config import Config
from ..scene import Loaded, Segmentation, Shape
from .segment import _lab

# A region with other artwork covering this much of its filled area is artwork itself.
ENCLOSED_ART = 0.02
# The matte: one region on this share of the image border, filling this much of the canvas.
BACKGROUND_BORDER = 0.6
BACKGROUND_FILLED = 0.6
# and this share of its pixels within color_merge of its colour (a flat matte).
BACKGROUND_FLAT = 0.95
# Knock out a region when the art between it and known background is at most this many
# times the region's own width (twice its largest inscribed radius).
WALL_RATIO = 1.5
# Art of other colours must cover at least this much of the canvas for interior knockout.
MIN_ART = 0.01


def _background(seg: Segmentation, rgb: np.ndarray, cfg: Config) -> Shape | None:
    H, W = seg.rid.shape
    border = np.r_[seg.rid[0], seg.rid[-1], seg.rid[1:-1, 0], seg.rid[1:-1, -1]]
    ids, counts = np.unique(border[border >= 0], return_counts=True)
    if not len(ids):
        return None
    best = int(ids[counts.argmax()])
    if counts.max() < BACKGROUND_BORDER * len(border):
        return None
    s = seg.shapes[best]
    full = s.vis.to_full((H, W))
    if ndi.binary_fill_holes(full).sum() < BACKGROUND_FILLED * H * W:
        return None
    # A matte is one flat colour. A region that also holds a smooth ramp (a gradient
    # orb that only the gradient stage separates) is not, and must stay whole.
    colour = _lab(np.array(s.color, np.uint8).reshape(1, 1, 3)).reshape(3)
    pixels = _lab(rgb[full].reshape(-1, 1, 3)).reshape(-1, 3)
    if np.mean(np.linalg.norm(pixels - colour, axis=1) < cfg.color_merge) < BACKGROUND_FLAT:
        return None
    return s


def _encloses_art(s: Shape, rid: np.ndarray, same: set[int]) -> bool:
    """Whether other artwork is drawn inside the region (in its holes)."""
    m = s.vis.a
    filled = ndi.binary_fill_holes(m)
    y0, x0 = s.vis.y0, s.vis.x0
    inside = rid[y0:y0 + m.shape[0], x0:x0 + m.shape[1]][filled & ~m]
    art = int(np.count_nonzero((inside >= 0) & ~np.isin(inside, list(same))))
    return art >= ENCLOSED_ART * int(filled.sum())


def knockout(seg: Segmentation, img: Loaded, cfg: Config) -> Segmentation:
    """Make the background colour transparent wherever it shows, keeping art of that colour."""
    bg = _background(seg, img.rgb, cfg)
    if bg is None:
        return seg
    H, W = seg.rid.shape
    lab = _lab(np.array([s.color for s in seg.shapes], np.uint8).reshape(-1, 1, 3)).reshape(-1, 3)
    same = np.linalg.norm(lab - lab[bg.id], axis=1) < cfg.color_merge
    candidates = {s.id for s in seg.shapes if same[s.id]}
    pending = {sid for sid in candidates - {bg.id} if not _encloses_art(seg.shapes[sid], seg.rid, candidates)}
    known = seg.rid == bg.id
    interior: set[int] = set()
    width = {}
    for sid in pending:
        m = np.pad(seg.shapes[sid].vis.a, 1)
        width[sid] = 2.0 * float(ndi.distance_transform_edt(m).max())
    while pending:
        wall = ndi.distance_transform_edt(~known)
        reached = set()
        for sid in pending:
            v = seg.shapes[sid].vis
            gap = float(wall[v.y0:v.y0 + v.a.shape[0], v.x0:v.x0 + v.a.shape[1]][v.a].min())
            if gap <= WALL_RATIO * width[sid] + 1.0:
                reached.add(sid)
        if not reached:
            break
        for sid in reached:
            known |= seg.shapes[sid].vis.to_full((H, W))
        interior |= reached
        pending -= reached
    # Background-coloured regions are knocked out, art of other colours must remain:
    # if almost nothing else is painted, the "background" was not a matte.
    art = int(np.count_nonzero((seg.rid >= 0) & ~np.isin(seg.rid, list(candidates))))
    if art < MIN_ART * H * W:
        interior = set()
    knocked = interior | {bg.id}
    rid = seg.rid.copy()
    rid[np.isin(rid, list(knocked))] = -1
    shapes = [s for s in seg.shapes if s.id not in knocked]
    remap = np.full(len(seg.shapes), -1, np.int32)
    for new, s in enumerate(shapes):
        remap[s.id] = new
        s.id = new
    rid = np.where(rid >= 0, remap[np.maximum(rid, 0)], -1).astype(np.int32)
    return Segmentation(rid=rid, shapes=shapes, palette=seg.palette)
