"""Evaluate descriptor and pixel rankings on disjoint font families."""
import argparse
import json
import random
from pathlib import Path

import cv2
import numpy as np

from scripts.font_shape_finder import read_atlas
from scripts.typographic_space import distances, fit_scaler, load_index

WORDS = [
    ("Harbor Coffee", "Harbor Roasters"),
    ("Independent Research", "Independent Studio"),
    ("Voting Library", "Voting Archive"),
    ("Maple and Sons", "Maple and Company"),
    ("Bright Garden", "Bright House"),
    ("North Market", "North District"),
    ("Field Journal", "Field Notes"),
    ("Silver Anchor", "Silver Harbor"),
]


def compose(doc, glyphs, text):
    """Compose a baseline aligned word using measured atlas gaps."""
    cap = float(doc["band"]["cap"])
    baseline = float(doc["band"]["baseline"])
    scale = 50 / cap
    track = float(doc.get("track") or cap * 0.08) * scale
    space = float(doc.get("space") or cap * 0.4) * scale
    pieces = []
    cursor = 0.
    for i, c in enumerate(text):
        if c.isspace():
            cursor += space
            continue
        if c not in glyphs:
            return None
        ink = glyphs[c]
        matrix = np.array([[scale, 0, 0], [0, scale, 84-baseline*scale]], np.float32)
        image = cv2.warpAffine(ink, matrix, (max(1, round(ink.shape[1]*scale)), 128))
        pieces.append((round(cursor), image))
        cursor += image.shape[1]
        if i+1 < len(text) and not text[i+1].isspace():
            cursor += max(-image.shape[1]*0.2, track)
    if not pieces:
        return None
    canvas = np.zeros((128, max(x+im.shape[1] for x, im in pieces)), np.uint8)
    for x, im in pieces:
        if x < 0:
            continue
        np.maximum(canvas[:, x:x+im.shape[1]], im, out=canvas[:, x:x+im.shape[1]])
    xs = np.flatnonzero((canvas >= 80).any(axis=0))
    return canvas[:, xs[0]:xs[-1]+1] if len(xs) else None


def iou(a, b):
    width = max(a.shape[1], b.shape[1])
    aa = np.zeros((128, width), bool)
    bb = np.zeros_like(aa)
    aa[:, :a.shape[1]] = a >= 128
    bb[:, :b.shape[1]] = b >= 128
    return float((aa & bb).sum() / max(1, (aa | bb).sum()))


def stretch(image, scale):
    return cv2.resize(image, (max(1, round(image.shape[1]*scale)), 128), interpolation=cv2.INTER_LINEAR)


def evaluate(atlas, index, queries=64, candidates=256, seed=42):
    vectors, scale, meta = load_index(index)
    rng = random.Random(seed)
    # One style per family keeps related styles from dominating the sample.
    by_family = {}
    for i, row in enumerate(meta):
        by_family.setdefault(row["family_name"].casefold(), []).append(i)
    families = sorted(by_family)
    rng.shuffle(families)
    if len(families) < queries+candidates:
        raise ValueError("Insufficient distinct families")
    def representative(family):
        ids = by_family[family]
        return min(ids, key=lambda i: ("regular" not in meta[i]["style_name"].casefold(), meta[i]["key"]))
    source_ids = [representative(f) for f in families[:queries]]
    candidate_ids = [representative(f) for f in families[queries:queries+candidates]]
    _, scale = fit_scaler(vectors[candidate_ids])
    def load(i):
        return read_atlas(atlas, meta[i]["key"])
    pool = [load(i) for i in candidate_ids]
    rows = []
    for qi, i in enumerate(source_ids):
        original, rewrite = WORDS[qi % len(WORDS)]
        doc, glyphs = load(i)
        ref = compose(doc, glyphs, original)
        ref_rewrite = compose(doc, glyphs, rewrite)
        if ref is None or ref_rewrite is None:
            continue
        total, layout, style = distances(vectors[i], vectors[candidate_ids], scale)
        scores = []
        for j, (cd, cg) in enumerate(pool):
            word, new = compose(cd, cg, original), compose(cd, cg, rewrite)
            if word is None or new is None or not np.isfinite(total[j]):
                continue
            factor = float(np.clip(ref.shape[1] / word.shape[1], .8, 1.25))
            scores.append((j, iou(ref, stretch(word, factor)),
                           iou(ref_rewrite, stretch(new, factor)), factor))
        if not scores:
            continue
        pixel = max(scores, key=lambda r: r[1])
        descriptor = min(scores, key=lambda r: total[r[0]])
        layout_only = min(scores, key=lambda r: layout[r[0]])
        style_only = min(scores, key=lambda r: style[r[0]])
        shortlist = sorted(scores, key=lambda r: total[r[0]])[:20]
        hybrid = max(shortlist, key=lambda r: r[1])
        oracle = max(scores, key=lambda r: r[2])
        rows.append({"family": meta[i]["family_name"], "original": original, "rewrite": rewrite,
                     **{name: {"key": meta[candidate_ids[r[0]]]["key"], "original_iou": r[1],
                               "rewrite_iou": r[2], "scale": r[3]}
                        for name, r in (("pixel", pixel), ("descriptor", descriptor),
                                        ("layout_only", layout_only), ("style_only", style_only),
                                        ("hybrid", hybrid), ("oracle", oracle))}})
    if not rows:
        raise ValueError("No evaluable cases")
    methods = ("pixel", "descriptor", "layout_only", "style_only", "hybrid", "oracle")
    summary = {m: {metric: float(np.mean([r[m][metric] for r in rows]))
                   for metric in ("original_iou", "rewrite_iou")} for m in methods}
    delta = np.array([r["descriptor"]["rewrite_iou"] - r["pixel"]["rewrite_iou"] for r in rows])
    nrng = np.random.default_rng(seed)
    boot = delta[nrng.integers(0, len(delta), size=(2000, len(delta)))].mean(axis=1)
    return {"seed": seed, "requested_queries": queries, "evaluated_queries": len(rows),
            "candidate_families": candidates, "features": len(vectors[0]),
            "summary": summary, "descriptor_minus_pixel_rewrite": float(delta.mean()),
            "paired_family_bootstrap_95pct": np.quantile(boot, [.025, .975]).tolist(),
            "descriptor_rewrite_wins": int((delta > 1e-9).sum()),
            "descriptor_rewrite_losses": int((delta < -1e-9).sum()),
            "notes": "One style per family. Source families excluded from candidates. "
                     "Feature scaling uses candidate families only. "
                     "Atlas composition approximates spacing; global width is fitted on original text only. "
                     "Descriptor uses the full source alphabet. Hybrid reranks its top 20 by original IoU. "
                     "Rewrite oracle uses the evaluation text and is not deployable. "
                     "Fixed phrase templates limit generalization.", "cases": rows}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("atlas", type=Path)
    p.add_argument("index", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--queries", type=int, default=64)
    p.add_argument("--candidates", type=int, default=256)
    p.add_argument("--seed", type=int, default=42)
    args = p.parse_args()
    report = evaluate(args.atlas, args.index, args.queries, args.candidates, args.seed)
    args.output.write_text(json.dumps(report, indent=2))
    print(json.dumps({k: v for k, v in report.items() if k != "cases"}, indent=2))


if __name__ == "__main__":
    main()
