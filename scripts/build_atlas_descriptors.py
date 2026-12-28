"""Build a compact numeric typographic descriptor cache from raster glyph atlases.

Stores pure statistical measurements (no font files, no glyph outlines) per style:
  - Per-glyph width/cap ratio, height/cap ratio, mean ink density, stem run-length
  - Global vertical/spacing ratios (x-height, ascender, descender, track, space, median density)

All outputs remain private/local when built from Adobe-derived atlases.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
import json
from pathlib import Path
import time
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image

CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
CHAR_TO_IDX = {c: i for i, c in enumerate(CHARS)}
LOWER_SHORT = set("acemnorsuvwxz")
ASCENDERS = set("bdfhklt")
DESCENDERS = set("gjpqy")


def _median_run_width(mask: np.ndarray) -> float:
    """Median horizontal dark-pixel run length inside a binary glyph mask."""
    if mask.size == 0 or not mask.any():
        return 0.0
    # Sample up to 16 evenly spaced rows with ink.
    ink_rows = np.where(mask.any(axis=1))[0]
    if len(ink_rows) == 0:
        return 0.0
    if len(ink_rows) > 16:
        ink_rows = ink_rows[np.linspace(0, len(ink_rows) - 1, 16, dtype=int)]
    runs: List[int] = []
    for y in ink_rows:
        row = mask[y].astype(np.int8)
        edges = np.diff(np.r_[0, row, 0])
        starts = np.where(edges == 1)[0]
        ends = np.where(edges == -1)[0]
        for s, e in zip(starts, ends):
            if e > s:
                runs.append(int(e - s))
    return float(np.median(runs)) if runs else 0.0


def extract_glyph_stats(crop: np.ndarray) -> Optional[Tuple[int, int, float, float]]:
    """Return ``(tight_w, tight_h, ink_density, median_stem_px)`` for one glyph."""
    if crop.ndim != 2 or min(crop.shape) < 2:
        return None
    ink_mask = crop < 210
    if not ink_mask.any():
        return None
    ys, xs = np.where(ink_mask)
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    tight = crop[y0:y1, x0:x1]
    tw, th = x1 - x0, y1 - y0
    if tw < 1 or th < 1:
        return None
    density = float((255.0 - tight.astype(np.float32)).mean() / 255.0)
    # Threshold at 60% of max darkness so low-res anti-aliased strokes keep core thickness.
    lo = float(tight.min())
    thresh = min(200.0, lo + (255.0 - lo) * 0.45)
    stem = _median_run_width(tight < thresh)
    return tw, th, density, stem


def _extract_one(task: Tuple[Path, dict]) -> Optional[Tuple[str, str, str, str, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]]:
    atlas_dir, row = task
    key = row["key"]
    base = atlas_dir / "atlas" / key
    meta_path = Path(str(base) + ".json")
    img_path = Path(str(base) + ".g.png")
    try:
        meta = json.loads(meta_path.read_text())
        with Image.open(img_path) as im:
            arr = np.asarray(im.convert("L"))
    except (OSError, ValueError, KeyError):
        return None

    band = meta.get("band", {})
    h = int(band.get("h") or arr.shape[0])
    cap = max(8.0, float(band.get("cap") or 50.0))
    baseline = float(band.get("baseline") or (h * 0.65))

    n_c = len(CHARS)
    width_r = np.full(n_c, np.nan, dtype=np.float32)
    height_r = np.full(n_c, np.nan, dtype=np.float32)
    density = np.full(n_c, np.nan, dtype=np.float32)
    stem_r = np.full(n_c, np.nan, dtype=np.float32)

    xh_vals, asc_vals, desc_vals = [], [], []
    for entry in meta.get("glyphs", []):
        ch = entry.get("c", "")
        ci = CHAR_TO_IDX.get(ch)
        if ci is None:
            continue
        x0 = max(0, int(entry["x0"]))
        x1 = min(arr.shape[1], int(entry["x1"]))
        if x1 <= x0:
            continue
        sl = arr[:h, x0:x1]
        stats = extract_glyph_stats(sl)
        if stats is None:
            continue
        tw, th, dens, stem = stats
        width_r[ci] = tw / cap
        height_r[ci] = th / cap
        density[ci] = dens
        stem_r[ci] = stem / cap

        # Track vertical profile ratios relative to baseline.
        ys = np.where(sl < 210)[0]
        if len(ys):
            top_y, bot_y = float(ys.min()), float(ys.max()) + 1.0
            if ch in LOWER_SHORT:
                xh_vals.append((baseline - top_y) / cap)
            elif ch in ASCENDERS:
                asc_vals.append((baseline - top_y) / cap)
            elif ch in DESCENDERS:
                desc_vals.append(max(0.0, (bot_y - baseline) / cap))

    valid_d = density[np.isfinite(density)]
    if len(valid_d) < 10:
        return None
    track_r = float(meta.get("track") or 0.0) / cap
    space_r = float(meta.get("space") or 0.0) / cap
    g_feats = np.array([
        float(np.median(xh_vals)) if xh_vals else np.nan,
        float(np.median(asc_vals)) if asc_vals else np.nan,
        float(np.median(desc_vals)) if desc_vals else np.nan,
        track_r,
        space_r,
        float(np.median(valid_d)),
    ], dtype=np.float32)

    return (
        key,
        row.get("slug", ""),
        row.get("family_name", ""),
        row.get("style_name", ""),
        width_r,
        height_r,
        density,
        stem_r,
        g_feats,
    )


def build_cache(atlas_dirs: Sequence[Path], out_path: Path, workers: int = 8, limit: int = 0) -> dict:
    t0 = time.perf_counter()
    tasks: List[Tuple[Path, dict]] = []
    seen = set()
    for d in atlas_dirs:
        csv_path = d / "index.csv"
        if not csv_path.exists():
            continue
        with csv_path.open(newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if str(row.get("glyph_ok", "1")) != "1":
                    continue
                k = row["key"]
                if k in seen:
                    continue
                seen.add(k)
                tasks.append((d, row))
    if limit > 0:
        tasks = tasks[:limit]

    keys, slugs, fams, styles = [], [], [], []
    widths, heights, densities, stems, globals_ = [], [], [], [], []
    with ProcessPoolExecutor(max_workers=max(1, workers)) as pool:
        for i, res in enumerate(pool.map(_extract_one, tasks, chunksize=64), 1):
            if res is None:
                continue
            k, sl, fm, st, wr, hr, de, sr, gf = res
            keys.append(k)
            slugs.append(sl)
            fams.append(fm)
            styles.append(st)
            widths.append(wr)
            heights.append(hr)
            densities.append(de)
            stems.append(sr)
            globals_.append(gf)
            if i % 5000 == 0:
                print(f"  {i}/{len(tasks)} ({time.perf_counter() - t0:.1f}s)", flush=True)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        out_path,
        chars=np.array(list(CHARS)),
        keys=np.array(keys, dtype=object),
        slugs=np.array(slugs, dtype=object),
        family_names=np.array(fams, dtype=object),
        style_names=np.array(styles, dtype=object),
        width_ratio=np.stack(widths).astype(np.float16),
        height_ratio=np.stack(heights).astype(np.float16),
        density=np.stack(densities).astype(np.float16),
        stem_ratio=np.stack(stems).astype(np.float16),
        global_feats=np.stack(globals_).astype(np.float32),
    )
    dt = time.perf_counter() - t0
    summary = {
        "styles": len(keys),
        "attempted": len(tasks),
        "out": str(out_path),
        "bytes": out_path.stat().st_size,
        "seconds": round(dt, 2),
    }
    return summary


def load_descriptor_cache(path: Path) -> dict:
    """Load descriptor arrays and build key / (slug, style) row index lookups."""
    data = np.load(path, allow_pickle=True)
    keys = [str(k) for k in data["keys"]]
    slugs = [str(s) for s in data["slugs"]]
    styles = [str(s) for s in data["style_names"]]
    width_r = data["width_ratio"].astype(np.float32)
    height_r = data["height_ratio"].astype(np.float32)
    density = data["density"].astype(np.float32)
    stem_r = data["stem_ratio"].astype(np.float32)
    with np.errstate(divide="ignore", invalid="ignore"):
        aspect_log = np.log(np.where((width_r > 0) & (height_r > 0), width_r / height_r, np.nan))
    by_key = {k: i for i, k in enumerate(keys)}
    by_exact = {(sl, st): i for i, (sl, st) in enumerate(zip(slugs, styles))}
    return {
        "keys": keys,
        "by_key": by_key,
        "by_exact": by_exact,
        "width_ratio": width_r,
        "height_ratio": height_r,
        "aspect_log": aspect_log,
        "density": density,
        "stem_ratio": stem_r,
        "global_feats": data["global_feats"].astype(np.float32),
    }


def score_descriptors(
    cache: dict,
    crop: np.ndarray,
    spans: Sequence[Tuple[int, int]],
    chars: Sequence[str],
    candidate_rows: Optional[np.ndarray] = None,
) -> Optional[np.ndarray]:
    """Compute vectorized descriptor distance (lower = better) for ``chars``.

    Uses per-glyph log aspect ratio (scale-invariant), relative glyph width rhythm,
    ink density, and stem thickness. Returns array aligned with ``candidate_rows``
    (or all rows in ``cache`` if ``candidate_rows`` is None).
    """
    if len(spans) != len(chars) or not spans:
        return None
    c_idxs, q_ar, q_dens, q_stem, q_w = [], [], [], [], []
    q_h_all = []
    for (x0, x1), ch in zip(spans, chars):
        ci = CHAR_TO_IDX.get(ch)
        if ci is None:
            continue
        st = extract_glyph_stats(crop[:, x0:x1])
        if st is None:
            continue
        tw, th, dens, stem = st
        c_idxs.append(ci)
        q_ar.append(np.log(max(tw, 1.0) / max(th, 1.0)))
        q_dens.append(dens)
        q_stem.append(stem)
        q_w.append(float(tw))
        q_h_all.append(float(th))
    if len(c_idxs) < 2:
        return None

    ci_arr = np.array(c_idxs, dtype=np.int32)
    # Approximate query cap-height by uppercase median (or 75th percentile of glyph heights).
    upper_h = [h for ch, h in zip(chars, q_h_all) if ch.isupper()]
    q_cap = float(np.median(upper_h)) if upper_h else float(np.percentile(q_h_all, 75))
    q_cap = max(4.0, q_cap)

    q_ar_v = np.array(q_ar, dtype=np.float32)
    q_d_v = np.array(q_dens, dtype=np.float32)
    q_s_v = np.array(q_stem, dtype=np.float32) / q_cap
    q_lw_v = np.log(np.maximum(np.array(q_w, dtype=np.float32), 1.0))
    q_lw_v -= float(q_lw_v.mean())

    rows = slice(None) if candidate_rows is None else candidate_rows
    c_ar = cache["aspect_log"][rows][:, ci_arr]
    c_d = cache["density"][rows][:, ci_arr]
    c_s = cache["stem_ratio"][rows][:, ci_arr]
    c_w = cache["width_ratio"][rows][:, ci_arr]

    valid = np.isfinite(c_ar) & np.isfinite(c_d) & np.isfinite(c_s) & (c_w > 0)
    n_valid = valid.sum(axis=1)
    min_need = max(2, len(ci_arr) // 2)

    ar_err = np.where(valid, np.abs(c_ar - q_ar_v[None, :]), 0.0).sum(axis=1) / np.maximum(n_valid, 1)
    d_err = np.where(valid, np.abs(c_d - q_d_v[None, :]), 0.0).sum(axis=1) / np.maximum(n_valid, 1)
    s_err = np.where(valid, np.abs(c_s - q_s_v[None, :]), 0.0).sum(axis=1) / np.maximum(n_valid, 1)

    with np.errstate(divide="ignore", invalid="ignore"):
        c_lw = np.where(valid, np.log(np.maximum(c_w, 1e-4)), 0.0)
    c_lw_mean = c_lw.sum(axis=1) / np.maximum(n_valid, 1)
    c_lw_c = np.where(valid, c_lw - c_lw_mean[:, None], 0.0)
    w_err = np.where(valid, np.abs(c_lw_c - q_lw_v[None, :]), 0.0).sum(axis=1) / np.maximum(n_valid, 1)

    dist = 1.0 * ar_err + 0.8 * w_err + 1.8 * d_err + 2.4 * s_err
    dist = np.where(n_valid >= min_need, dist, np.inf)
    return dist.astype(np.float32)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas-dir", type=Path, action="append", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()
    print(json.dumps(build_cache(args.atlas_dir, args.out, workers=args.workers, limit=args.limit), indent=2))


if __name__ == "__main__":
    main()
