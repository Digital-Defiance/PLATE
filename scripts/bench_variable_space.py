"""Compare default and fitted variable fonts on held out families and text."""
import argparse
import json
import random
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

from scripts.bench_typographic_space import WORDS, iou, stretch
from scripts.fit_variable_space import axes, discover, font_instance, optimize
from scripts.font_shape_finder import CHARS
from scripts.typographic_space import distances, fit_scaler


def render(font, text):
    _, top, _, bottom = font.getbbox("H", anchor="ls")
    scale = 50 / (bottom-top)
    left, top, right, bottom = font.getbbox(text, anchor="ls")
    if right <= left or bottom <= top:
        raise ValueError("Empty text")
    image = Image.new("L", (right-left+4, bottom-top+4), 0)
    ImageDraw.Draw(image).text((2-left, 2-top), text, font=font, fill=255, anchor="ls")
    matrix = np.array([[scale, 0, 0], [0, scale, 84+(top-2)*scale]], np.float32)
    ink = cv2.warpAffine(np.asarray(image), matrix, (round(image.width*scale), 128))
    xs = np.flatnonzero((ink >= 80).any(axis=0))
    if not len(xs):
        raise ValueError("Empty rendered text")
    return ink[:, xs[0]:xs[-1]+1]


def evaluate(root, queries=8, candidates=24, shortlist=3, seed=17):
    # Discovery stops as soon as the requested family sample is complete.
    fonts = discover(root, seed, queries+candidates)
    if len(fonts) < queries+candidates:
        raise ValueError("Insufficient variable font families")
    source, pool = fonts[:queries], fonts[queries:queries+candidates]
    vectors = np.stack([v for _, _, v in pool])
    _, scale = fit_scaler(vectors)
    rows = []
    for i, (path, family, _) in enumerate(source):
        axis = axes(path)
        rng = random.Random(seed+i)
        values = [lo + (hi-lo)*rng.uniform(.2, .8) if tag in ("wght", "wdth", "opsz") else default
                  for tag, lo, default, hi in axis]
        font = font_instance(path, values)
        from scripts.fit_variable_space import glyph_atlas
        from scripts.typographic_space import describe
        target = describe(*glyph_atlas(font, set(CHARS)))
        original, rewrite = WORDS[i % len(WORDS)]
        ref, ref_new = render(font, original), render(font, rewrite)
        total, _, _ = distances(target, vectors, scale)
        nearest = np.argsort(total, kind="stable")[:shortlist]
        def measure(candidate, original=original, rewrite=rewrite, ref=ref, ref_new=ref_new):
            a, b = render(candidate, original), render(candidate, rewrite)
            factor = float(np.clip(ref.shape[1]/a.shape[1], .8, 1.25))
            return {"original_iou": iou(ref, stretch(a, factor)),
                    "rewrite_iou": iou(ref_new, stretch(b, factor)), "scale": factor}
        defaults = [measure(font_instance(p)) for p, _, _ in pool]
        pixel = max(range(len(pool)), key=lambda j: defaults[j]["original_iou"])
        tuned = []
        for j in nearest:
            result = optimize(pool[j][0], target, scale, max_iterations=5, max_evaluations=100)
            tuned.append((int(j), result, measure(font_instance(pool[j][0], result["values"]))))
        best = min(tuned, key=lambda t: t[1]["score"])
        first = int(nearest[0])
        rows.append({"family": family, "original": original, "rewrite": rewrite,
                     "pixel": {"family": pool[pixel][1], **defaults[pixel]},
                     "descriptor": {"family": pool[first][1], **defaults[first]},
                     "selected_default": {"family": pool[best[0]][1], **defaults[best[0]]},
                     "variable": {"family": pool[best[0]][1], "axes": best[1]["axes"], **best[2]}})
    summary = {m: {k: float(np.mean([r[m][k] for r in rows])) for k in ("original_iou", "rewrite_iou")}
               for m in ("pixel", "descriptor", "selected_default", "variable")}
    return {"seed": seed, "queries": queries, "candidate_families": candidates, "shortlist": shortlist,
            "summary": summary, "cases": rows,
            "notes": "Small synthetic sample of disjoint variable font families. Source axes sampled "
                     "within bounds. Real font rendering uses Pillow. Original text sets a bounded "
                     "horizontal scale reused for the rewrite. Axis fitting uses full alphabet "
                     "descriptors and a small regularizer. Results are exploratory."}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--queries", type=int, default=8)
    p.add_argument("--candidates", type=int, default=24)
    p.add_argument("--shortlist", type=int, default=3)
    p.add_argument("--seed", type=int, default=17)
    args = p.parse_args()
    if min(args.queries, args.candidates, args.shortlist) < 1 or args.shortlist > args.candidates:
        p.error("Positive counts required and shortlist must not exceed candidates")
    result = evaluate(args.root, args.queries, args.candidates, args.shortlist, args.seed)
    args.output.write_text(json.dumps(result, indent=2))
    print(json.dumps({k: v for k, v in result.items() if k != "cases"}, indent=2))


if __name__ == "__main__":
    main()
