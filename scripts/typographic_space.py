"""Compact measurements and substitution experiments for Latin font atlases."""
import argparse
import csv
import json
from pathlib import Path

import cv2
import numpy as np

from scripts.font_shape_finder import CHARS, read_atlas

DIAGNOSTIC = "ageRMOSno"
LAYOUT = len(CHARS) + 4
FEATURES = (["ink_width_" + c for c in CHARS]
            + ["x_height", "ascender", "descender", "overshoot"]
            + ["stroke", "vertical_stroke", "horizontal_stroke", "slant", "terminal_flare", "density"]
            + [f"{c}_{m}" for c in DIAGNOSTIC
               for m in ("fill", "cx", "cy", "var_x", "var_y", "cov_xy")])


def _bounds(ink, baseline, cap):
    ys, xs = np.where(ink >= 128)
    if not len(xs):
        return None
    return (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)


def _runs(line):
    edges = np.diff(np.r_[0, line.astype(np.int8), 0])
    return np.flatnonzero(edges == -1) - np.flatnonzero(edges == 1)


def describe(doc, glyphs):
    """Measure ink geometry in cap units. Missing measurements are NaN."""
    cap = float(doc["band"]["cap"])
    baseline = float(doc["band"]["baseline"])
    if cap <= 0:
        raise ValueError("Invalid cap height")
    bounds = {c: b for c, ink in glyphs.items()
              if (b := _bounds(ink, baseline, cap)) is not None}
    values = np.full(len(FEATURES), np.nan, np.float32)
    for i, c in enumerate(CHARS):
        if c in bounds:
            x0, _, x1, _ = bounds[c]
            values[i] = (x1 - x0) / cap

    def measure(chars, fn):
        a = [fn(bounds[c]) for c in chars if c in bounds]
        return float(np.median(a)) if a else np.nan

    values[len(CHARS):LAYOUT] = [
        measure("xzvwnm", lambda b: (baseline - b[1]) / cap),
        measure("hkbdlf", lambda b: (baseline - b[1]) / cap),
        measure("gjpqy", lambda b: max(0, b[3] - baseline) / cap),
        measure("OS", lambda b: (baseline - b[1]) / cap)
        - measure("HE", lambda b: (baseline - b[1]) / cap),
    ]
    strokes, vertical, horizontal, slants, flares, densities = [], [], [], [], [], []
    for c in "HInoE":
        if c not in bounds:
            continue
        x0, y0, x1, y1 = bounds[c]
        mask = (glyphs[c][y0:y1, x0:x1] >= 128).astype(np.uint8)
        densities.append(float(mask.mean()))
        dt = cv2.distanceTransform(mask, cv2.DIST_L2, 5)
        ridge = (dt > 0) & (dt >= cv2.dilate(dt, np.ones((3, 3), np.uint8)) - 1e-4)
        if ridge.any():
            strokes.append(float(2 * np.median(dt[ridge]) / cap))
        if c in "HI":
            rows = [_runs(r) for r in mask[len(mask)//3:2*len(mask)//3]]
            cols = [_runs(r) for r in mask.T[len(mask.T)//3:2*len(mask.T)//3]]
            vr = [v for r in rows for v in r if v > 0]
            hr = [v for r in cols for v in r if v > 0]
            if vr:
                vertical.append(float(np.median(vr) / cap))
            if hr:
                horizontal.append(float(np.median(hr) / cap))
            mid = float(mask[len(mask)//2].sum())
            if mid:
                flares.append(float(mask[:max(1, len(mask)//8)].sum(axis=1).mean() / mid))
        if c in "Hn":
            k = max(1, len(mask)//4)
            a, b = np.where(mask[:k])[1], np.where(mask[-k:])[1]
            if len(a) and len(b):
                slants.append(float((a.mean() - b.mean()) / max(1, len(mask)-k)))
    def median(a):
        return float(np.median(a)) if a else np.nan
    values[LAYOUT:LAYOUT+6] = list(map(median, (strokes, vertical, horizontal, slants, flares, densities)))
    offset = LAYOUT + 6
    for c in DIAGNOSTIC:
        if c in bounds:
            x0, y0, x1, y1 = bounds[c]
            mask = (glyphs[c][y0:y1, x0:x1] >= 128).astype(np.uint8)
            m = cv2.moments(mask, binaryImage=True)
            if m["m00"]:
                mass = m["m00"]
                w, h = mask.shape[1], mask.shape[0]
                values[offset:offset+6] = [
                    mass / (w*h), m["m10"]/mass/w, m["m01"]/mass/h,
                    m["mu20"]/mass/(w*w), m["mu02"]/mass/(h*h),
                    m["mu11"]/mass/(w*h),
                ]
        offset += 6
    return values


def fit_scaler(vectors):
    """Scale features using the candidate catalog only."""
    with np.errstate(invalid="ignore"):
        center = np.nanmedian(vectors, axis=0)
        spread = np.nanmedian(np.abs(vectors - center), axis=0) * 1.4826
    center = np.nan_to_num(center)
    return center, np.maximum(np.nan_to_num(spread), 0.025)


def distances(query, candidates, scale, layout_weight=0.5):
    if not 0 <= layout_weight <= 1:
        raise ValueError("Layout weight must be between zero and one")
    valid = np.isfinite(candidates) & np.isfinite(query)[None, :]
    delta = np.minimum(np.abs(candidates - query) / scale, 4)
    def group(a, b):
        mask = valid[:, a:b]
        count = mask.sum(axis=1)
        mean = np.where(mask, delta[:, a:b], 0).sum(axis=1) / np.maximum(count, 1)
        coverage = count / max(1, np.isfinite(query[a:b]).sum())
        return np.where(count > 0, mean + (1 - coverage), np.inf)
    layout, style = group(0, LAYOUT), group(LAYOUT, len(FEATURES))
    total = np.zeros(len(candidates))
    if layout_weight:
        total += layout_weight * layout
    if layout_weight < 1:
        total += (1-layout_weight) * style
    return total, layout, style


def build_index(directory, output, limit=None):
    if output.exists():
        raise ValueError("Output already exists")
    with (directory / "index.csv").open(newline="") as f:
        rows = [r for r in csv.DictReader(f) if r.get("source") == "font-file" and r.get("glyph_ok") == "1"]
    if limit:
        rows = rows[:limit]
    vectors, meta, rejected = [], [], []
    for row in rows:
        try:
            doc, glyphs = read_atlas(directory / "atlas", row["key"])
            vector = describe(doc, glyphs)
            if np.isfinite(vector[:len(CHARS)]).sum() < 20:
                raise ValueError("Insufficient Latin coverage")
            vectors.append(vector)
            meta.append({k: row.get(k, "") for k in ("key", "family_name", "style_name")})
        except (OSError, ValueError, KeyError) as e:
            rejected.append({"key": row["key"], "error": str(e)})
    if not vectors:
        raise ValueError("No eligible styles")
    vectors = np.stack(vectors)
    _, scale = fit_scaler(vectors)
    output.mkdir(parents=True)
    np.savez(output / "vectors.npz", vectors=vectors, scale=scale)
    (output / "styles.json").write_text(json.dumps(meta, ensure_ascii=False))
    (output / "features.json").write_text(json.dumps(FEATURES))
    return {"styles": len(meta), "features": len(FEATURES), "rejected": rejected}


def load_index(path):
    if json.loads((path / "features.json").read_text()) != FEATURES:
        raise ValueError("Descriptor schema mismatch")
    with np.load(path / "vectors.npz") as data:
        return data["vectors"], data["scale"], json.loads((path / "styles.json").read_text())


def resolve_key(atlas, name):
    """Resolve a key, style name, or unambiguous family name."""
    if Path(name).name == name and (atlas / (name + ".json")).is_file():
        return name
    with (atlas.parent / "index.csv").open(newline="") as f:
        rows = [r for r in csv.DictReader(f) if r.get("glyph_ok") == "1"]
    norm = name.strip().casefold()
    matches = [r for r in rows if r.get("style_name", "").casefold() == norm]
    if not matches:
        matches = [r for r in rows if r.get("family_name", "").casefold() == norm]
    if len(matches) > 1:
        regular = [r for r in matches if r.get("style_name", "").casefold() == norm + " regular"]
        if len(regular) == 1:
            matches = regular
    if len(matches) != 1:
        raise ValueError("Font name is missing or ambiguous; use an atlas key")
    return matches[0]["key"]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    b = sub.add_parser("index")
    b.add_argument("dataset", type=Path)
    b.add_argument("output", type=Path)
    b.add_argument("--limit", type=int)
    m = sub.add_parser("match")
    m.add_argument("atlas", type=Path)
    m.add_argument("key")
    m.add_argument("index", type=Path)
    m.add_argument("--layout-weight", type=float, default=0.5)
    m.add_argument("--top", type=int, default=5)
    args = p.parse_args()
    if args.command == "index":
        print(json.dumps(build_index(args.dataset, args.output, args.limit), indent=2))
    else:
        try:
            doc, glyphs = read_atlas(args.atlas, resolve_key(args.atlas, args.key))
        except (ValueError, OSError) as error:
            p.error(str(error))
        vectors, scale, meta = load_index(args.index)
        total, layout, style = distances(describe(doc, glyphs), vectors, scale, args.layout_weight)
        order = np.argsort(total, kind="stable")[:max(0, args.top)]
        print(json.dumps([{**meta[i], "distance": float(total[i]), "layout": float(layout[i]),
                           "style": float(style[i])} for i in order if np.isfinite(total[i])], indent=2))


if __name__ == "__main__":
    main()
