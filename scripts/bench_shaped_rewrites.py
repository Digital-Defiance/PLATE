"""Evaluate frozen layout fits on unseen rewrites of local font specimens."""
import argparse
import json
import math
import random
from contextlib import ExitStack
from pathlib import Path

import cv2
import numpy as np

from scripts.bench_typographic_space import iou, stretch
from scripts.font_shape_finder import CHARS
from scripts.resolve_atlas_fonts import resolve
from scripts.shaped_layout import Shaper
from scripts.shaped_raster import Rasterizer

PHRASES = [
    ("Amber Studio", "Amber Gallery"), ("Blue Harbor", "Blue Compass"),
    ("Canyon Works", "Canyon Foundry"), ("East Orchard", "East Market"),
    ("Paper Lantern", "Paper House"), ("Quiet River", "Quiet Valley"),
    ("Summit Journal", "Summit Review"), ("Winter Field", "Winter Garden"),
]


def bounded_scale(reference, candidate):
    if reference <= 0 or candidate <= 0:
        raise ValueError("Widths must be positive")
    return float(np.clip(reference / candidate, .8, 1.25))


def relative_error(reference, predicted):
    if reference <= 0 or predicted <= 0:
        raise ValueError("Widths must be positive")
    return abs(predicted / reference - 1)


def choose(original_iou, shaped_ratio, penalty=.1):
    """Select using original-text scores only."""
    if penalty < 0 or shaped_ratio <= 0:
        raise ValueError("Invalid layout penalty or ratio")
    return original_iou - penalty * abs(math.log(shaped_ratio))


def tracking_for_advance(source_per_cap, candidate_per_cap, candidate_cap_em, glyph_count, limit=.08):
    if source_per_cap <= 0 or candidate_per_cap <= 0 or candidate_cap_em <= 0 or glyph_count < 1:
        raise ValueError("Invalid shaped metrics")
    if glyph_count == 1:
        return 0.
    return float(np.clip((source_per_cap-candidate_per_cap)*candidate_cap_em/(glyph_count-1),
                         -limit, limit))


def pixel_fit(reference, candidate):
    """Fit horizontal scale on original shaped rasters only."""
    center = bounded_scale(reference.shape[1], candidate.shape[1])
    scales = {1., *(float(np.clip(center*f, .8, 1.25)) for f in (.96, .98, 1., 1.02, 1.04))}
    return max(((iou(reference, stretch(candidate, scale)), scale) for scale in sorted(scales)),
               key=lambda pair: (pair[0], -abs(math.log(pair[1]))))


def iou_scaled(reference, candidate, scale):
    width = max(1, round(candidate.shape[1]*scale))
    resized = cv2.resize(candidate, (width, reference.shape[0]), interpolation=cv2.INTER_LINEAR)
    canvas_width = max(reference.shape[1], resized.shape[1])
    a = np.zeros((reference.shape[0], canvas_width), bool)
    b = np.zeros_like(a)
    a[:, :reference.shape[1]] = reference >= 128
    b[:, :resized.shape[1]] = resized >= 128
    return float((a & b).sum()/max(1, (a | b).sum()))


def summarize(rows, seed=42):
    methods = ("pixel_fitted_scale", "pixel_shaped_scale", "layout_shaped_scale", "shaped_tracking")
    if not rows:
        raise ValueError("No evaluated cases")
    summary = {}
    for method in methods:
        summary[method] = {
            metric: float(np.mean([r[method][metric] for r in rows]))
            for metric in ("original_relative_error", "rewrite_relative_error", "original_iou", "rewrite_iou")
        }
    delta = np.array([r["shaped_tracking"]["rewrite_relative_error"]
                      - r["pixel_fitted_scale"]["rewrite_relative_error"] for r in rows])
    rng = np.random.default_rng(seed)
    bootstrap = delta[rng.integers(0, len(delta), (2000, len(delta)))].mean(axis=1)
    return {"methods": summary, "tracking_minus_pixel_rewrite_error": float(delta.mean()),
            "tracking_paired_bootstrap_95pct": np.quantile(bootstrap, [.025, .975]).tolist(),
            "tracking_wins": int((delta < -1e-9).sum()), "tracking_losses": int((delta > 1e-9).sum()),
            "ties": int((abs(delta) <= 1e-9).sum())}


def evaluate(atlas, index, font_root, queries=48, candidates=192, seed=915):
    meta = json.loads((index / "styles.json").read_text())
    families = {}
    for row in meta:
        families.setdefault(row["family_name"].casefold(), []).append(row)
    names = sorted(families)
    random.Random(seed).shuffle(names)
    if queries < 1 or candidates < 1 or len(names) < queries + candidates:
        raise ValueError("Insufficient distinct families")

    with ExitStack() as stack:
        records = []
        for family in names:
            # Use one indexed style per family and skip files that cannot be resolved.
            styles = sorted(families[family], key=lambda r: (
                "regular" not in r["style_name"].casefold(), "italic" in r["style_name"].casefold(), r["key"]))
            for style in styles:
                doc = json.loads((atlas / (style["key"] + ".json")).read_text())
                resolved = resolve(doc, font_root, CHARS)
                if resolved["file_status"] != "renderable":
                    continue
                try:
                    shaper = stack.enter_context(Shaper(Path(resolved["font_file"]), resolved["face_index"]))
                    raster = stack.enter_context(Rasterizer(Path(resolved["font_file"]), resolved["face_index"]))
                    axes = resolved["axis_values"]
                    cap = shaper.cap_height(axes)
                except (OSError, ValueError):
                    continue
                records.append((style, shaper, raster, axes, cap))
                break
            if len(records) == queries + candidates:
                break
        if len(records) < queries + candidates:
            raise ValueError("Insufficient renderable families")
        sources, pool = records[:queries], records[queries:]
        rows, images = [], {}
        for qi, (source, shaper, raster, axes, cap) in enumerate(sources):
            original, rewrite = PHRASES[qi % len(PHRASES)]
            ref = raster.render(shaper, original, axes)
            ref_width = shaper.width(original, axes) / cap
            scored = []
            for style, cs, cr, ca, cc in pool:
                cache_key = (style["key"], original)
                if cache_key not in images:
                    images[cache_key] = cr.render(cs, original, ca)
                word = images[cache_key]
                width = cs.width(original, ca) / cc
                shaped_scale = bounded_scale(ref_width, width)
                pixel, pixel_scale = pixel_fit(ref, word)
                ratio = ref_width / width
                layout_iou = iou(ref, stretch(word, shaped_scale))
                count = len(cs.shape(original, ca))
                tracking = tracking_for_advance(ref_width, width, cc, count)
                tracked_word = cr.render(cs, original, ca, tracking)
                tracking_iou = iou(ref, tracked_word)
                scored.append((style["key"], pixel, choose(layout_iou, ratio), pixel_scale, shaped_scale,
                               cs, cr, ca, cc, word, tracking, tracking_iou))
            if not scored:
                continue
            pixel_best = max(scored, key=lambda r: r[1])
            layout_best = max(scored, key=lambda r: r[2])
            tracking_best = max(scored, key=lambda r: r[11])
            # Rewrites are first shaped after all original-only decisions are frozen.
            ref_rewrite_width = shaper.width(rewrite, axes) / cap
            ref_rewrite = raster.render(shaper, rewrite, axes)
            result = {"source_key": source["key"], "source_family": source["family_name"],
                      "original": original, "rewrite": rewrite}
            for method, winner, scale in (
                ("pixel_fitted_scale", pixel_best, pixel_best[3]),
                ("pixel_shaped_scale", pixel_best, pixel_best[4]),
                ("layout_shaped_scale", layout_best, layout_best[4]),
                ("shaped_tracking", tracking_best, 1.),
            ):
                key, _, _, _, _, cs, cr, ca, cc, word, tracking, _ = winner
                applied_tracking = tracking if method == "shaped_tracking" else 0.
                original_word = cr.render(cs, original, ca, applied_tracking)
                result[method] = {"key": key, "scale": scale,
                                  "original_iou": iou(ref, stretch(original_word, scale)),
                                  "tracking_em": applied_tracking,
                                  "rewrite_iou": iou(ref_rewrite,
                                                     stretch(cr.render(cs, rewrite, ca, applied_tracking), scale)),
                                  "original_relative_error": relative_error(
                                      ref_width, (cs.width(original, ca)
                                                  + applied_tracking*(len(cs.shape(original, ca))-1))/cc*scale),
                                  "rewrite_relative_error": relative_error(ref_rewrite_width,
                                                                           (cs.width(rewrite, ca)
                                                                            + applied_tracking
                                                                            * (len(cs.shape(rewrite, ca))-1))/cc*scale)}
            rows.append(result)
    return {"seed": seed, "candidate_families": candidates, "cases": rows, **summarize(rows, seed),
            "notes": "One style per disjoint local font family. HarfBuzz shaping and unhinted FreeType "
                     "rasterization supply original and rewrite images. Original pixel IoU selects the baseline. "
                     "Layout selection subtracts 0.1 times absolute log shaped-width ratio. "
                     "Widths use HarfBuzz advances normalized by H ink height. Source font metrics are known "
                     "in this synthetic evaluation. All scales are bounded to 0.8–1.25 and frozen for rewrites. "
                     "The same eight phrase pairs repeat across families."}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("atlas", "index", "font_root", "output"):
        p.add_argument(name, type=Path)
    p.add_argument("--queries", type=int, default=48)
    p.add_argument("--candidates", type=int, default=192)
    p.add_argument("--seed", type=int, default=915)
    args = p.parse_args()
    result = evaluate(args.atlas, args.index, args.font_root, args.queries, args.candidates, args.seed)
    args.output.write_text(json.dumps(result, indent=2))
    print(json.dumps({k: v for k, v in result.items() if k != "cases"}, indent=2))


if __name__ == "__main__":
    main()
