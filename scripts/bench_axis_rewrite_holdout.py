"""Test original-text axis fitting on held-out rewrites and font families."""
import argparse
import json
import random
from contextlib import ExitStack
from pathlib import Path

import numpy as np

from scripts.bench_real_adaptive import normalize_height
from scripts.bench_shaped_rewrites import PHRASES, relative_error
from scripts.fit_real_axes_shaped import candidate_fit, optimize_axes
from scripts.fit_variable_space import axes as font_axes
from scripts.font_shape_finder import CHARS
from scripts.resolve_atlas_fonts import resolve
from scripts.shaped_layout import Shaper
from scripts.shaped_raster import Rasterizer

UNSEEN_PHRASES = [
    ("Beacon Editions", "Beacon Parlour"),
    ("Fieldglass Union", "Fieldglass Almanac"),
    ("Marble Orbit", "Marble Lantern"),
    ("Open Window Press", "Open Window Library"),
    ("Red Cedar Works", "Red Cedar Market"),
    ("Threadline Goods", "Threadline Studio"),
    ("Western Measure", "Western Archive"),
    ("Yellow Finch Collective", "Yellow Finch Company"),
]


def summarize(cases, seed=915):
    if not cases:
        raise ValueError("No held-out cases")
    methods = ("pixel_baseline", "axis_tuned")
    out = {}
    for method in methods:
        out[method] = {metric: float(np.mean([case[method][metric] for case in cases]))
                       for metric in ("original_iou", "rewrite_iou", "rewrite_width_error")}
    delta = np.array([case["axis_tuned"]["rewrite_iou"]-case["pixel_baseline"]["rewrite_iou"]
                      for case in cases])
    rng = np.random.default_rng(seed)
    boot = delta[rng.integers(0, len(delta), (2000, len(delta)))].mean(axis=1)
    return {"methods": out, "axis_minus_pixel_rewrite_iou": float(delta.mean()),
            "paired_family_bootstrap_95pct": np.quantile(boot, [.025, .975]).tolist(),
            "axis_wins": int((delta > 1e-9).sum()), "axis_losses": int((delta < -1e-9).sum()),
            "ties": int((abs(delta) <= 1e-9).sum())}


def outcome(source_rewrite_width, source_image, rewrite_image, shaper, raster,
            axes, original, rewrite, scale, tracking):
    cap = shaper.cap_height(axes)
    original_image = normalize_height(raster.render(shaper, original, axes, tracking), source_image.shape[0])
    rewrite_image_fit = normalize_height(raster.render(shaper, rewrite, axes, tracking), rewrite_image.shape[0])
    from scripts.bench_shaped_rewrites import iou_scaled
    width = shaper.width(rewrite, axes)
    glyph_count = len(shaper.shape(rewrite, axes))
    predicted = (width + tracking*max(0, glyph_count-1))/cap*scale
    return {"original_iou": iou_scaled(source_image, original_image, scale),
            "rewrite_iou": iou_scaled(rewrite_image, rewrite_image_fit, scale),
            "rewrite_width_error": relative_error(source_rewrite_width, predicted)}


def evaluate(atlas, index, font_root, shortlist=20, queries=48, candidates=192,
             seed=915, phrases=PHRASES):
    if not phrases:
        raise ValueError("Phrase set is empty")
    meta = json.loads((index / "styles.json").read_text())
    families = {}
    for row in meta:
        families.setdefault(row["family_name"].casefold(), []).append(row)
    names = sorted(families)
    random.Random(seed).shuffle(names)
    if shortlist < 1 or queries < 1 or candidates < shortlist or len(names) < queries+candidates:
        raise ValueError("Insufficient families or invalid shortlist")

    with ExitStack() as stack:
        records = []
        for family in names:
            styles = sorted(families[family], key=lambda r: (
                "regular" not in r["style_name"].casefold(), "italic" in r["style_name"].casefold(), r["key"]))
            for style in styles:
                doc = json.loads((atlas / (style["key"] + ".json")).read_text())
                resolved = resolve(doc, font_root, CHARS)
                if resolved["file_status"] != "renderable":
                    continue
                try:
                    path = Path(resolved["font_file"])
                    shaper = stack.enter_context(Shaper(path, resolved["face_index"]))
                    raster = stack.enter_context(Rasterizer(path, resolved["face_index"]))
                    axis = font_axes(path)
                    initial = {tag: resolved["axis_values"].get(tag, default)
                               for tag, _, default, _ in axis}
                    cap = shaper.cap_height(initial)
                except (OSError, ValueError):
                    continue
                records.append((style, shaper, raster, axis, initial, cap))
                break
            if len(records) == queries+candidates:
                break
        if len(records) < queries+candidates:
            raise ValueError("Insufficient renderable families")
        sources, pool = records[:queries], records[queries:]
        result = []
        for qi, (source, source_shaper, source_raster, _, source_axes, source_cap) in enumerate(sources):
            original, rewrite = phrases[qi % len(phrases)]
            source_image = normalize_height(source_raster.render(source_shaper, original, source_axes))
            rewrite_image = normalize_height(source_raster.render(source_shaper, rewrite, source_axes))
            source_rewrite_width = source_shaper.width(rewrite, source_axes)/source_cap
            scored = []
            for style, shaper, raster, axis, initial, cap in pool:
                base = candidate_fit(source_image, shaper, raster, original, initial)
                scored.append({"key": style["key"], "style": style["style_name"], "fit": base["fit"],
                               "scale": base["scale"], "tracking_em": base["tracking_em"],
                               "shaper": shaper, "raster": raster, "axis": axis, "initial": initial,
                               "cap": cap})
            pixel = max(scored, key=lambda row: row["fit"])
            shortlist_rows = sorted(scored, key=lambda row: (-row["fit"], row["key"]))[:shortlist]
            tuned = []
            for item in shortlist_rows:
                axis, initial = item["axis"], item["initial"]
                def score(values, it=item, specification=axis, reference=source_image, text=original):
                    values_map = dict(zip((a[0] for a in specification), values))
                    return candidate_fit(reference, it["shaper"], it["raster"], text, values_map)
                optimized = optimize_axes(axis, [initial[a[0]] for a in axis], score) if axis else {
                    "axes": {}, "fit": item["fit"], "scale": item["scale"],
                    "tracking_em": item["tracking_em"], "axis_evaluations": 1}
                tuned.append({**item, **optimized})
            axis_winner = max(tuned, key=lambda row: (row["fit"], row["key"]))
            pixel_axes = pixel["initial"]
            base_result = outcome(source_rewrite_width, source_image, rewrite_image,
                                  pixel["shaper"], pixel["raster"], pixel_axes, original, rewrite,
                                  pixel["scale"], pixel["tracking_em"])
            # Evaluate rewrite only after the axis candidate and parameters are fixed.
            tuned_axes = axis_winner["axes"]
            axis_result = outcome(source_rewrite_width, source_image, rewrite_image,
                                  axis_winner["shaper"], axis_winner["raster"], tuned_axes,
                                  original, rewrite, axis_winner["scale"], axis_winner["tracking_em"])
            for measure, item, report in (("pixel_baseline", pixel, base_result),
                                          ("axis_tuned", axis_winner, axis_result)):
                report.update({"key": item["key"], "style": item["style"], "scale": item["scale"],
                               "tracking_em": item["tracking_em"],
                               "axes": item["initial"] if measure == "pixel_baseline" else item["axes"]})
            result.append({"source_family": source["family_name"], "original": original, "rewrite": rewrite,
                           "shortlist": shortlist, "pixel_baseline": base_result,
                           "axis_tuned": axis_result, "winner_changed": pixel["key"] != axis_winner["key"]})
    return {"seed": seed, "queries": queries, "candidate_families": candidates,
            "axis_shortlist": shortlist, "cases": result, **summarize(result, seed),
            "phrase_pairs": len(phrases),
            "notes": "Source and candidate families are disjoint. All selection, tracking, scale and axis "
                     "tuning use only original text. Rewrites are rendered after choices are frozen. Axis tuning "
                     "uses only the top pixel shortlist. Source font metrics are known in this synthetic test. "
                     "Eight phrase pairs repeat across families. Candidate files are local Google Fonts."}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("atlas", "index", "font_root", "output"):
        p.add_argument(name, type=Path)
    p.add_argument("--shortlist", type=int, default=20)
    p.add_argument("--queries", type=int, default=48)
    p.add_argument("--candidates", type=int, default=192)
    p.add_argument("--seed", type=int, default=915)
    p.add_argument("--phrase-set", choices=("shared", "unseen"), default="shared")
    args = p.parse_args()
    phrases = PHRASES if args.phrase_set == "shared" else UNSEEN_PHRASES
    result = evaluate(args.atlas, args.index, args.font_root, args.shortlist,
                      args.queries, args.candidates, args.seed, phrases)
    args.output.write_text(json.dumps(result, indent=2))
    print(json.dumps({k: v for k, v in result.items() if k != "cases"}, indent=2))


if __name__ == "__main__":
    main()
