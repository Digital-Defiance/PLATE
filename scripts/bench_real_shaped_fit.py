"""Compare shaped width and pixel fits on the annotated wordmark crops."""
import argparse
import json
from contextlib import ExitStack
from pathlib import Path

import numpy as np

from scripts.bench_real_adaptive import (
    fit_score,
    normalize_height,
    read_crop,
    stretch_height,
)
from scripts.shaped_layout import Shaper
from scripts.shaped_raster import Rasterizer


def fixed_iou(query, candidate, scale):
    candidate = normalize_height(candidate, query.shape[0])
    candidate = stretch_height(candidate, max(1, round(candidate.shape[1]*scale)))
    width = max(query.shape[1], candidate.shape[1])
    a = np.zeros((query.shape[0], width), bool)
    b = np.zeros_like(a)
    a[:, :query.shape[1]] = query >= 128
    b[:, :candidate.shape[1]] = candidate >= 128
    return float((a & b).sum()/max(1, (a | b).sum()))


def shaped_scale(query, shaper, text, axes):
    cap = shaper.cap_height(axes)
    advance = shaper.width(text, axes)
    if cap <= 0 or advance <= 0:
        raise ValueError("Invalid shaped font metrics")
    observed_width_per_cap = query.shape[1] / query.shape[0]
    return float(np.clip(observed_width_per_cap / (advance/cap), .8, 1.25))


def tracking_estimate(query, candidate, cap_height_em, count):
    if count < 2 or cap_height_em <= 0:
        return 0.
    delta_per_gap_px = (query.shape[1] - candidate.shape[1]) / (count-1)
    # At a 64 px cap, one em is 64/cap-height-em pixels.
    return float(np.clip(delta_per_gap_px * cap_height_em / query.shape[0], -.08, .08))


def evaluate(report):
    result, omitted = [], []
    with ExitStack() as stack:
        for case in json.loads(report.read_text())["cases"]:
            text = case["text"]
            if any(not c.isascii() for c in text):
                omitted.append({"text": text, "reason": "Non-ASCII text"})
                continue
            query = normalize_height(read_crop(Path(case["image"])))
            candidates = []
            for entry in case["methods"]["500"]["alternatives"]:
                if entry.get("file_status") != "renderable":
                    continue
                path, axes = Path(entry["font_file"]), entry.get("axis_values", {})
                shaper = stack.enter_context(Shaper(path, entry.get("face_index", 0)))
                raster = stack.enter_context(Rasterizer(path, entry.get("face_index", 0)))
                cap = shaper.cap_height(axes)
                word = raster.render(shaper, text, axes)
                pixel_iou, pixel_scale = fit_score(query, word)
                width_scale = shaped_scale(query, shaper, text, axes)
                width_iou = fixed_iou(query, word, width_scale)
                glyph_count = len(shaper.shape(text, axes))
                track = tracking_estimate(query, normalize_height(word), cap, glyph_count)
                tracked = raster.render(shaper, text, axes, track)
                track_iou = fixed_iou(query, tracked, 1.)
                candidates.append({"key": entry["key"], "style": entry["style"],
                                   "font_file": str(path), "face_index": entry.get("face_index", 0),
                                   "axis_values": axes,
                                   "pixel_fit": {"iou": pixel_iou, "scale": pixel_scale},
                                   "shaped_width": {"iou": width_iou, "scale": width_scale,
                                                    "advance_per_cap": shaper.width(text, axes)/cap},
                                   "shaped_tracking": {"iou": track_iou, "tracking_em": track}})
            if candidates:
                methods = {}
                for method in ("pixel_fit", "shaped_width", "shaped_tracking"):
                    winner = max(candidates, key=lambda c: c[method]["iou"])
                    methods[method] = {"key": winner["key"], "style": winner["style"],
                                       **winner[method]}
                result.append({"text": text, "image": case["image"],
                               "candidates": candidates, "methods": methods})
            else:
                omitted.append({"text": text, "reason": "No renderable candidates"})
    return {"cases": result, "omitted": omitted,
            "notes": "Four prepared crops and three fixed-500 families per crop. HarfBuzz axes are frozen "
                     "at indexed values. Pixel fit searches horizontal scale. Shaped-width scale uses observed "
                     "crop width/height divided by candidate advance per H-cap height. Tracking is estimated "
                     "from observed and rendered ink widths, distributed over shaped glyph gaps and clamped "
                     "to +/-0.08 em. No original font identities are known."}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("report", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    result = evaluate(args.report)
    args.output.write_text(json.dumps(result, indent=2))
    for case in result["cases"]:
        print(case["text"], {m: (v["style"], round(v["iou"], 3), round(v.get("scale", v.get("tracking_em", 0)), 3))
                            for m, v in case["methods"].items()})


if __name__ == "__main__":
    main()
