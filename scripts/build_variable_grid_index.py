"""Build a multi-instance virtual variable-axis grid index across all 584 OFL variable fonts.

Instead of indexing each Google Fonts OFL variable font only at its default axis
position (typically wght=400, wdth=100), samples key weight & width presets
(e.g. wght in {300, 400, 600, 750, 900} x wdth in {75, 100, 125}) so condensed,
extended, light, bold, and heavy logos retrieve both the right variable family
AND an accurate starting (wght, wdth) preset in <5 ms.

100% Google Fonts OFL, zero Adobe data.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import time
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from scripts.fit_variable_space import font_vector
from scripts.typographic_space import FEATURES, fit_scaler

_WGHT_TARGETS = (300.0, 400.0, 600.0, 750.0, 900.0)


def _sample_axis_presets(axes_spec: Sequence[Sequence]) -> List[Tuple[Tuple[float, ...], Dict[str, float]]]:
    """Return deduplicated ``(axis_tuple_in_fvar_order, changed_or_key_dict)`` presets.

    Always places the exact default tuple first.
    """
    tags = [str(a[0]) for a in axes_spec]
    mins = [float(a[1]) for a in axes_spec]
    defs = [float(a[2]) for a in axes_spec]
    maxs = [float(a[3]) for a in axes_spec]

    wght_i = tags.index("wght") if "wght" in tags else -1
    wdth_i = tags.index("wdth") if "wdth" in tags else -1

    # Candidate wght values (always include default).
    wght_vals: List[float] = []
    if wght_i >= 0 and maxs[wght_i] - mins[wght_i] >= 60.0:
        lo, df, hi = mins[wght_i], defs[wght_i], maxs[wght_i]
        wght_vals.append(df)
        for t in _WGHT_TARGETS:
            clamped = max(lo, min(hi, t))
            if all(abs(clamped - prev) >= 85.0 for prev in wght_vals):
                wght_vals.append(round(clamped, 1))

    # Candidate wdth values (only if span >= 18).
    wdth_vals: List[float] = []
    if wdth_i >= 0 and maxs[wdth_i] - mins[wdth_i] >= 18.0:
        lo, df, hi = mins[wdth_i], defs[wdth_i], maxs[wdth_i]
        wdth_vals.append(df)
        cond = max(lo, min(hi, max(75.0, lo)))
        if abs(cond - df) >= 10.0:
            wdth_vals.append(round(cond, 1))
        ext = max(lo, min(hi, min(125.0, hi)))
        if all(abs(ext - prev) >= 10.0 for prev in wdth_vals):
            wdth_vals.append(round(ext, 1))

    presets: List[Tuple[Tuple[float, ...], Dict[str, float]]] = []
    seen = set()

    def add_tuple(vec_vals: List[float]) -> None:
        tup = tuple(round(float(x), 2) for x in vec_vals)
        if tup in seen:
            return
        seen.add(tup)
        preset_map: Dict[str, float] = {}
        if wght_i >= 0:
            preset_map["wght"] = tup[wght_i]
        if wdth_i >= 0:
            preset_map["wdth"] = tup[wdth_i]
        if not preset_map and tags:
            preset_map[tags[0]] = tup[0]
        presets.append((tup, preset_map))

    # 1. Exact default first
    add_tuple(list(defs))

    # 2. Weight sweep at default width
    for w in wght_vals:
        cur = list(defs)
        cur[wght_i] = w
        add_tuple(cur)

    # 3. Non-default width crossed with regular & bold weights
    if wdth_vals:
        cross_weights = [defs[wght_i]] if wght_i >= 0 else [0.0]
        if wght_i >= 0:
            bold_w = max(mins[wght_i], min(maxs[wght_i], 750.0))
            if abs(bold_w - defs[wght_i]) >= 90.0:
                cross_weights.append(round(bold_w, 1))
        for wd in wdth_vals:
            if abs(wd - defs[wdth_i]) < 1e-3:
                continue
            for cw in cross_weights:
                cur = list(defs)
                cur[wdth_i] = wd
                if wght_i >= 0:
                    cur[wght_i] = cw
                add_tuple(cur)

    return presets


def _eval_font_presets(task: Tuple[int, dict]) -> List[Tuple[int, Dict[str, float], np.ndarray]]:
    font_idx, entry = task
    path = Path(entry["path"])
    presets = _sample_axis_presets(entry.get("axes", []))
    out: List[Tuple[int, Dict[str, float], np.ndarray]] = []
    for tup, pmap in presets:
        try:
            vec = font_vector(path, tup).astype(np.float32)
            if int(np.isfinite(vec[:62]).sum()) >= 20:
                out.append((font_idx, pmap, vec))
        except (OSError, ValueError, RuntimeError):
            continue
    return out


def build_grid(src_dir: Path, out_dir: Path, workers: int = 6, limit: int = 0) -> dict:
    t0 = time.perf_counter()
    fonts = json.loads((src_dir / "fonts.json").read_text(encoding="utf-8"))
    if limit > 0:
        fonts = fonts[:limit]

    tasks = [(i, entry) for i, entry in enumerate(fonts)]
    instances: List[dict] = []
    vectors_list: List[np.ndarray] = []

    with ProcessPoolExecutor(max_workers=max(1, workers)) as pool:
        for done, batch in enumerate(pool.map(_eval_font_presets, tasks, chunksize=8), 1):
            for f_idx, pmap, vec in batch:
                instances.append({"font_index": f_idx, "preset": pmap})
                vectors_list.append(vec)
            if done % 100 == 0 or done == len(tasks):
                print(f"  {done}/{len(tasks)} fonts -> {len(instances)} instances ({time.perf_counter() - t0:.1f}s)", flush=True)

    if not vectors_list:
        raise ValueError("No variable font instances rendered")

    mat = np.stack(vectors_list).astype(np.float32)
    _, scale = fit_scaler(mat)

    out_dir.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out_dir / "vectors.npz", vectors=mat, scale=scale)
    (out_dir / "fonts.json").write_text(json.dumps(fonts, indent=2), encoding="utf-8")
    (out_dir / "instances.json").write_text(json.dumps(instances), encoding="utf-8")
    (out_dir / "features.json").write_text(json.dumps(FEATURES), encoding="utf-8")

    return {
        "families": len(fonts),
        "instances": len(instances),
        "features": int(mat.shape[1]),
        "vectors_bytes": (out_dir / "vectors.npz").stat().st_size,
        "seconds": round(time.perf_counter() - t0, 2),
        "out": str(out_dir),
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--src", type=Path, default=Path("out/typographic-variable-index-full"))
    p.add_argument("--out", type=Path, default=Path("out/typographic-variable-grid-v1"))
    p.add_argument("--workers", type=int, default=6)
    p.add_argument("--limit", type=int, default=0)
    args = p.parse_args()
    print(json.dumps(build_grid(args.src, args.out, args.workers, args.limit), indent=2))


if __name__ == "__main__":
    main()
