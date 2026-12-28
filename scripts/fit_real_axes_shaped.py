"""Fit variable font axes to real wordmark crops with shaped raster scores."""
import argparse
import json
from contextlib import ExitStack
from pathlib import Path

import numpy as np

from scripts.bench_real_adaptive import fit_score, normalize_height, read_crop
from scripts.fit_variable_space import axes as font_axes
from scripts.shaped_layout import Shaper
from scripts.shaped_raster import Rasterizer


def optimize_axes(axis, initial, score):
    if len(axis) != len(initial):
        raise ValueError("Axis count mismatch")
    if any(not a[1] <= v <= a[3] for a, v in zip(axis, initial)):
        raise ValueError("Initial axis coordinate outside bounds")
    cache = {}

    def evaluate(values):
        values = tuple(round(float(x), 4) for x in values)
        if values not in cache:
            cache[values] = score(values)
        return cache[values]

    best_values = tuple(initial)
    best = evaluate(best_values)
    for step in (None, .10, .035):
        for i, (_, low, _, high) in enumerate(axis):
            if high <= low:
                continue
            trials = (np.linspace(low, high, 5) if step is None else
                      np.clip([best_values[i]-step*(high-low), best_values[i]+step*(high-low)],
                              low, high))
            for value in trials:
                candidate = list(best_values)
                candidate[i] = float(value)
                outcome = evaluate(candidate)
                if outcome["fit"] > best["fit"] + 1e-9:
                    best_values, best = tuple(candidate), outcome
    return {"axes": dict(zip((a[0] for a in axis), best_values)),
            "fit": best["fit"], "scale": best["scale"], "tracking_em": best["tracking_em"],
            "axis_evaluations": len(cache)}


def candidate_fit(query, shaper, raster, text, values):
    best = None
    for tracking in (0., -.04, .04, -.08, .08):
        score, scale = fit_score(query, raster.render(shaper, text, values, tracking))
        item = {"fit": score, "scale": scale, "tracking_em": tracking}
        if best is None or (score, -abs(tracking)) > (best["fit"], -abs(best["tracking_em"])):
            best = item
    return best


def evaluate(report):
    result = []
    with ExitStack() as stack:
        for case in report["cases"]:
            query = normalize_height(read_crop(Path(case["image"])))
            candidates = []
            for item in case["methods"]["500"]["alternatives"]:
                if item.get("file_status") != "renderable":
                    continue
                path = Path(item["font_file"])
                shaper = stack.enter_context(Shaper(path, item.get("face_index", 0)))
                raster = stack.enter_context(Rasterizer(path, item.get("face_index", 0)))
                axis = font_axes(path)
                initial = [item.get("axis_values", {}).get(tag, default)
                           for tag, _, default, _ in axis]
                baseline = candidate_fit(query, shaper, raster, case["text"], dict(zip((a[0] for a in axis), initial)))

                def score(values, q=query, s=shaper, r=raster, text=case["text"], spec=axis):
                    return candidate_fit(q, s, r, text,
                                         dict(zip((a[0] for a in spec), values)))

                if axis:
                    tuned = optimize_axes(axis, initial, score)
                else:
                    tuned = {"axes": {}, "fit": baseline["fit"], "scale": baseline["scale"],
                             "tracking_em": baseline["tracking_em"], "axis_evaluations": 1}
                candidates.append({"key": item["key"], "style": item["style"],
                                   "font_file": str(path), "face_index": item.get("face_index", 0),
                                   "baseline": {**baseline, "axes": dict(zip((a[0] for a in axis), initial))},
                                   "tuned": tuned})
            if candidates:
                result.append({"text": case["text"], "image": case["image"], "candidates": candidates,
                               "baseline_winner": max(candidates, key=lambda x: x["baseline"]["fit"])["key"],
                               "tuned_winner": max(candidates, key=lambda x: x["tuned"]["fit"])["key"]})
    return {"cases": result,
            "notes": "Three fixed-500 candidates per real crop. Fit uses the source crop itself, HarfBuzz shaping "
                     "and unhinted FreeType. Both baseline and tuned fits profile five tracking settings and "
                     "bounded width scale. Variable axes are refined using source-crop pixel IoU. This is "
                     "in-sample tuning with no source-font identity or rewrite ground truth."}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("report", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    result = evaluate(json.loads(args.report.read_text()))
    args.output.write_text(json.dumps(result, indent=2))
    for case in result["cases"]:
        print(case["text"], [(c["style"], round(c["baseline"]["fit"], 3),
                             round(c["tuned"]["fit"], 3)) for c in case["candidates"]])


if __name__ == "__main__":
    main()
