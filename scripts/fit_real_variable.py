"""Fit local font instances to annotated wordmark crops and compare axes."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from scripts.bench_real_adaptive import fit_score, normalize_height, read_crop
from scripts.fit_variable_space import axes, latin_coverage


class TextRenderer:
    """Render Latin glyphs with pair kerning at high resolution."""

    def __init__(self, path, text, face_index=0, size=192):
        self.axis = axes(path)
        self.font = ImageFont.truetype(str(path), size, index=face_index,
                                       layout_engine=ImageFont.Layout.BASIC)
        self.text, self.size = text, size
        self.coverage = latin_coverage(path)
        if any(not c.isspace() and c not in self.coverage for c in text):
            raise ValueError("Text contains unsupported characters")

    def run(self, values):
        if self.axis:
            self.font.set_variation_by_axes(list(values))
        font = self.font
        glyphs, pen, previous = [], 0., ""
        for index, c in enumerate(self.text):
            if previous:
                pen += font.getlength(previous + c) - font.getlength(previous) - font.getlength(c)
            left, top, right, bottom = font.getbbox(c, anchor="ls")
            if right > left and bottom > top and not c.isspace():
                im = Image.new("L", (right-left+4, bottom-top+4))
                ImageDraw.Draw(im).text((2-left, 2-top), c, font=font, fill=255, anchor="ls")
                glyphs.append((index, pen+left, top, np.asarray(im)[2:-2, 2:-2].copy()))
            pen += font.getlength(c)
            previous = c
        if not glyphs:
            raise ValueError("Text rendered no ink")
        return glyphs

    def compose(self, glyphs, tracking):
        placed = [(round(x + i*tracking*self.size), y, im) for i, x, y, im in glyphs]
        left = min(x for x, _, _ in placed)
        top = min(y for _, y, _ in placed)
        right = max(x+im.shape[1] for x, _, im in placed)
        bottom = max(y+im.shape[0] for _, y, im in placed)
        out = np.zeros((bottom-top, right-left), np.uint8)
        for x, y, im in placed:
            region = out[y-top:y-top+im.shape[0], x-left:x-left+im.shape[1]]
            np.maximum(region, im, out=region)
        return out


def fit_instance(axis, initial, score_run):
    """Profile tracking equally for the indexed instance and every axis trial."""
    if len(axis) != len(initial):
        raise ValueError("Axis count mismatch")
    if any(not a[1] <= v <= a[3] for a, v in zip(axis, initial)):
        raise ValueError("Initial coordinates outside axis bounds")
    cache = {}

    def evaluate(values):
        key = tuple(round(float(v), 4) for v in values)
        if key not in cache:
            # score_run renders once and evaluates the tracking grid.
            cache[key] = score_run(key)
        return cache[key]

    initial = tuple(initial)
    baseline = evaluate(initial)
    best_values, best = initial, baseline
    for step in (None, .10, .035):
        for i, (_, lo, _, hi) in enumerate(axis):
            if hi <= lo:
                continue
            if step is None:
                trials = np.linspace(lo, hi, 5)
            else:
                trials = np.clip([best_values[i] - step*(hi-lo),
                                  best_values[i] + step*(hi-lo)], lo, hi)
            for v in trials:
                values = list(best_values)
                values[i] = float(v)
                result = evaluate(values)
                if result["fit"] > best["fit"] + 1e-9:
                    best_values, best = tuple(values), result
    return {"baseline": {**baseline, "axes": dict(zip((a[0] for a in axis), initial))},
            "optimized": {**best, "axes": dict(zip((a[0] for a in axis), best_values))},
            "axis_evaluations": len(cache)}


def fit_candidate(query, candidate, text):
    renderer = TextRenderer(Path(candidate["font_file"]), text, candidate.get("face_index", 0))
    initial = [candidate.get("axis_values", {}).get(tag, default)
               for tag, _, default, _ in renderer.axis]

    def score_run(values):
        glyphs = renderer.run(values)
        best = None
        # Prefer less tracking when scores tie.
        for tracking in (0., -.02, .02, -.04, .04, -.06, .06, -.08, .08):
            word = renderer.compose(glyphs, tracking)
            score, scale = fit_score(query, word)
            if best is None or score > best["fit"]:
                best = {"fit": score, "tracking_em": tracking, "horizontal_scale": scale}
        return best

    return fit_instance(renderer.axis, initial, score_run)


def evaluate(report):
    cases, omitted = [], list(report.get("omitted", []))
    for case in report["cases"]:
        query = normalize_height(read_crop(Path(case["image"])))
        candidates = []
        for candidate in case["methods"]["500"]["alternatives"]:
            if candidate.get("file_status") != "renderable":
                omitted.append({"text": case["text"], "key": candidate["key"], "reason": "Font unavailable"})
                continue
            try:
                result = fit_candidate(query, candidate, case["text"])
            except (OSError, ValueError, AttributeError) as error:
                omitted.append({"text": case["text"], "key": candidate["key"], "reason": str(error)})
                continue
            candidates.append({**candidate, **result})
        if candidates:
            cases.append({"text": case["text"], "image": case["image"], "candidates": candidates,
                          "baseline_winner": max(candidates, key=lambda c: c["baseline"]["fit"])["key"],
                          "optimized_winner": max(candidates, key=lambda c: c["optimized"]["fit"])["key"]})
    return {"cases": cases, "omitted": omitted,
            "notes": "Same local renderer, tracking grid and bounded horizontal scaling for both fits. "
                     "Axes are selected on the source crop. No font identity or rewrite ground truth."}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("report", type=Path, help="Resolved real wordmark report")
    p.add_argument("output", type=Path)
    args = p.parse_args()
    result = evaluate(json.loads(args.report.read_text()))
    args.output.write_text(json.dumps(result, indent=2))
    for case in result["cases"]:
        print(case["text"], [(c["style"], round(c["baseline"]["fit"], 4),
                             round(c["optimized"]["fit"], 4)) for c in case["candidates"]])


if __name__ == "__main__":
    main()
