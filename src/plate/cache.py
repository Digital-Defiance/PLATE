"""Opt-in disk cache for stage-1 ``segment(img, cfg)`` outputs.

Keyed by SHA-256 over the raw source file bytes, engine version, JPEG source flag,
and every ``Config`` field read by ``load_image`` or ``segment``. Stored as pure
NumPy compressed archives (``allow_pickle=False``) with atomic rename on write so
corrupt/partial entries cannot poison subsequent runs and downstream levers
(``simplify``, ``snap_tolerance``, ``strokes``, ``gradients``, ``group_depth``, …)
can be swept without repeating k-means / bilateral / coverage edge assignment.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path

import numpy as np

from . import __version__
from .config import Config
from .masks import Mask
from .scene import Segmentation, Shape

CACHE_SCHEMA_VERSION = 1

# Exhaustive set of Config levers read by imageio.load_image() and stages.segment.segment().
SEGMENT_CONFIG_FIELDS: tuple[str, ...] = (
    "work_size",
    "upscale",
    "denoise",
    "interior_noise",
    "max_colors",
    "color_merge",
    "palette",
    "filter_speckle",
    "edge_threshold",
    "jpeg_edges",
    "segmenter",
)


def segmentation_cache_key(
    path: Path | str,
    cfg: Config,
    *,
    source_is_jpeg: bool | None = None,
) -> str:
    """Deterministic SHA-256 hex digest for ``path`` + segmentation-affecting ``cfg``."""
    h = hashlib.sha256()
    h.update(Path(path).read_bytes())
    meta = {
        "schema": CACHE_SCHEMA_VERSION,
        "engine": __version__,
        "source_is_jpeg": source_is_jpeg,
        "cfg": {name: getattr(cfg, name) for name in SEGMENT_CONFIG_FIELDS},
    }
    h.update(b"\x00")
    h.update(json.dumps(meta, sort_keys=True, separators=(",", ":")).encode("utf-8"))
    return h.hexdigest()


def load_segmentation(
    cache_dir: Path | str,
    key: str,
    expected_hw: tuple[int, int],
) -> Segmentation | None:
    """Load a cached ``Segmentation`` or return ``None`` on miss / validation mismatch."""
    target = Path(cache_dir) / f"{key}.npz"
    if not target.is_file():
        return None
    try:
        with np.load(target, allow_pickle=False) as arc:
            rid = np.array(arc["rid"], dtype=np.int32, copy=True)
            palette = np.array(arc["palette"], dtype=np.uint8, copy=True)
            colors = np.array(arc["colors"], dtype=np.uint8, copy=False)
            boxes = np.array(arc["boxes"], dtype=np.int32, copy=False)
    except Exception:  # noqa: BLE001 - treat corrupt/unreadable cache entry as a miss
        return None

    H, W = expected_hw
    if rid.shape != (H, W) or palette.ndim != 2 or palette.shape[1] != 3:
        return None
    if colors.ndim != 2 or colors.shape[1] != 3 or boxes.shape != (len(colors), 4):
        return None

    shapes: list[Shape] = []
    for sid in range(len(boxes)):
        y0, x0, h, w = (int(v) for v in boxes[sid])
        if y0 < 0 or x0 < 0 or h <= 0 or w <= 0 or y0 + h > H or x0 + w > W:
            return None
        sub = (rid[y0:y0 + h, x0:x0 + w] == sid).copy()
        m = Mask(sub, y0, x0)
        r, g, b = (int(v) for v in colors[sid])
        shapes.append(Shape(id=sid, color=(r, g, b), vis=m, full=m))
    return Segmentation(rid=rid, shapes=shapes, palette=palette)


def save_segmentation(cache_dir: Path | str, key: str, seg: Segmentation) -> Path:
    """Atomically write ``seg`` to ``<cache_dir>/<key>.npz`` without pickle."""
    cdir = Path(cache_dir)
    cdir.mkdir(parents=True, exist_ok=True)
    target = cdir / f"{key}.npz"
    n = len(seg.shapes)
    colors = np.zeros((n, 3), dtype=np.uint8)
    boxes = np.zeros((n, 4), dtype=np.int32)
    for idx, s in enumerate(seg.shapes):
        colors[idx] = s.color
        boxes[idx] = (s.vis.y0, s.vis.x0, s.vis.a.shape[0], s.vis.a.shape[1])

    fd, tmp_name = tempfile.mkstemp(dir=cdir, prefix=f".{key[:12]}.", suffix=".npz")
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        np.savez_compressed(tmp_path, rid=seg.rid, palette=seg.palette, colors=colors, boxes=boxes)
        os.replace(tmp_path, target)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise
    return target
