"""Choose glyph resolution on development families and evaluate fresh families."""
import argparse
import json
import random
from pathlib import Path

import numpy as np

from scripts.bench_typographic_space import WORDS, compose, iou, stretch
from scripts.compact_glyph_space import distances, encode
from scripts.font_shape_finder import read_atlas

RESOLUTIONS = ((6, 4), (8, 6), (12, 6), (12, 12), (24, 12))
FINAL_WORDS = [
    ("Amber Studio", "Amber Gallery"), ("Blue Harbor", "Blue Compass"),
    ("Canyon Works", "Canyon Foundry"), ("East Orchard", "East Market"),
    ("Paper Lantern", "Paper House"), ("Quiet River", "Quiet Valley"),
    ("Summit Journal", "Summit Review"), ("Winter Field", "Winter Garden"),
]


def evaluate(atlas, index, seed=2718):
    meta = json.loads((index / "styles.json").read_text())
    with np.load(index / "shapes.npz") as data:
        shapes, widths = data["shapes"], data["widths"]
    by_family = {}
    for i, row in enumerate(meta):
        by_family.setdefault(row["family_name"].casefold(), []).append(i)
    names = sorted(by_family)
    random.Random(42).shuffle(names)
    names = names[320:]
    random.Random(137).shuffle(names)
    names = names[384:]
    random.Random(seed).shuffle(names)
    if len(names) < 384:
        raise ValueError("Insufficient fresh families")
    def representative(name):
        return min(by_family[name], key=lambda i: (
            "regular" not in meta[i]["style_name"].casefold(), meta[i]["key"]))
    sources = [representative(n) for n in names[:128]]
    candidates = [representative(n) for n in names[128:384]]
    pool = [read_atlas(atlas, meta[i]["key"]) for i in candidates]
    packed = {r: encode(shapes[candidates], *r) for r in RESOLUTIONS}

    def run(source, original, rewrite, resolutions):
        doc, glyphs = read_atlas(atlas, meta[source]["key"])
        ref, ref_new = compose(doc, glyphs, original), compose(doc, glyphs, rewrite)
        if ref is None or ref_new is None:
            return None
        scores = {}
        for j, (cd, cg) in enumerate(pool):
            a, b = compose(cd, cg, original), compose(cd, cg, rewrite)
            if a is None or b is None:
                continue
            factor = float(np.clip(ref.shape[1]/a.shape[1], .8, 1.25))
            scores[j] = (iou(ref, stretch(a, factor)), iou(ref_new, stretch(b, factor)))
        if not scores:
            return None
        pixel = max(scores, key=lambda j: scores[j][0])
        oracle = max(scores, key=lambda j: scores[j][1])
        methods = {}
        for r in resolutions:
            query = encode(shapes[source], *r)
            distance = distances(query, widths[source], packed[r], widths[candidates])
            shortlist = [int(j) for j in np.argsort(distance, kind="stable")[:50] if j in scores]
            if not shortlist:
                continue
            best = max(shortlist, key=lambda j: scores[j][0])
            methods[str(r)] = {"pixel_recall": pixel in shortlist, "oracle_recall": oracle in shortlist,
                               "rewrite_iou": scores[best][1]}
        return {"family": meta[source]["family_name"], "pixel_rewrite": scores[pixel][1], "methods": methods}

    dev = [run(i, *WORDS[n % len(WORDS)], RESOLUTIONS) for n, i in enumerate(sources[:32])]
    dev = [r for r in dev if r and len(r["methods"]) == len(RESOLUTIONS)]
    if not dev:
        raise ValueError("No development cases")
    def summary(rows, resolutions):
        return {str(r): {k: float(np.mean([x["methods"][str(r)][k] for x in rows]))
                         for k in ("pixel_recall", "oracle_recall", "rewrite_iou")} for r in resolutions}
    development = summary(dev, RESOLUTIONS)
    # Select the smallest resolution within three percentage points of best
    # development recall. No heldout results enter this choice.
    best_recall = max(x["pixel_recall"] for x in development.values())
    chosen = min((r for r in RESOLUTIONS if development[str(r)]["pixel_recall"] >= best_recall-.03),
                 key=lambda r: r[0]*r[1])
    test = [run(i, *FINAL_WORDS[n % len(FINAL_WORDS)], [chosen]) for n, i in enumerate(sources[32:])]
    test = [r for r in test if r and str(chosen) in r["methods"]]
    if not test:
        raise ValueError("No heldout cases")
    delta = np.array([r["methods"][str(chosen)]["rewrite_iou"] - r["pixel_rewrite"] for r in test])
    rng = np.random.default_rng(seed)
    boot = delta[rng.integers(0, len(delta), (2000, len(delta)))].mean(axis=1)
    return {"seed": seed, "shortlist": 50, "development_cases": len(dev), "heldout_cases": len(test),
            "development": development, "chosen": list(chosen), "heldout": summary(test, [chosen]),
            "heldout_pixel_rewrite": float(np.mean([r["pixel_rewrite"] for r in test])),
            "rewrite_delta": float(delta.mean()), "delta_interval_95pct": np.quantile(boot, [.025, .975]).tolist(),
            "notes": "Disjoint source and candidate families, excluding earlier experiments. "
                     "Resolution selected on development pixel recall only. Heldout phrases are new. "
                     "Atlas spacing is approximate. Pixel ranking reranks each shortlist.",
            "development_cases_detail": dev, "heldout_cases_detail": test}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("atlas", type=Path)
    p.add_argument("index", type=Path, help="Full glyph shape index")
    p.add_argument("output", type=Path)
    p.add_argument("--seed", type=int, default=2718)
    args = p.parse_args()
    result = evaluate(args.atlas, args.index, args.seed)
    args.output.write_text(json.dumps(result, indent=2))
    print(json.dumps({k: v for k, v in result.items() if not k.endswith("_detail")}, indent=2))


if __name__ == "__main__":
    main()
