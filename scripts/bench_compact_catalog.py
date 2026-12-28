"""Compare compact retrieval with exhaustive text fitting across the catalog."""
import argparse
import json
import random
import time
from pathlib import Path

import numpy as np

from scripts.bench_compact_glyphs import FINAL_WORDS
from scripts.bench_typographic_space import compose, iou, stretch
from scripts.compact_glyph_space import distances, encode
from scripts.font_shape_finder import describe, read_atlas

SIZES = (50, 100, 200, 500)


def evaluate(atlas, index, queries=16, seed=981):
    meta = json.loads((index / "styles.json").read_text())
    schema = json.loads((index / "schema.json").read_text())
    with np.load(index / "glyphs.npz") as data:
        packed, widths = data["packed"], data["widths"]
    by_family = {}
    for i, row in enumerate(meta):
        by_family.setdefault(row["family_name"].casefold(), []).append(i)
    # Exclude families used in the three earlier experiments.
    names = sorted(by_family)
    random.Random(42).shuffle(names)
    names = names[320:]
    random.Random(137).shuffle(names)
    names = names[384:]
    random.Random(2718).shuffle(names)
    names = names[384:]
    random.Random(seed).shuffle(names)
    if not 1 <= queries <= len(names):
        raise ValueError("Insufficient fresh query families")
    selected = names[:queries]
    ids = [min(by_family[n], key=lambda i: ("regular" not in meta[i]["style_name"].casefold(), meta[i]["key"]))
           for n in selected]
    excluded = {i for n in selected for i in by_family[n]}
    refs, rankings = [], []
    retrieval_seconds = 0.
    for n, i in enumerate(ids):
        original, rewrite = FINAL_WORDS[n % len(FINAL_WORDS)]
        doc, glyphs = read_atlas(atlas, meta[i]["key"])
        a, b = compose(doc, glyphs, original), compose(doc, glyphs, rewrite)
        if a is None or b is None:
            raise ValueError("Query lacks required characters")
        refs.append((original, rewrite, a, b))
        shape, w = describe(doc, glyphs)
        q = encode(shape, schema["height"], schema["width"])
        start = time.perf_counter()
        score = distances(q, w, packed, widths)
        if excluded:
            score[list(excluded)] = np.inf
        rankings.append(np.argsort(score, kind="stable"))
        retrieval_seconds += time.perf_counter() - start

    # Score original text exhaustively. Each atlas is loaded once.
    scores = np.full((queries, len(meta)), -np.inf)
    scales = np.ones_like(scores)
    start = time.perf_counter()
    for j, row in enumerate(meta):
        if j in excluded:
            continue
        doc, glyphs = read_atlas(atlas, row["key"])
        words = {text: compose(doc, glyphs, text) for text in {r[0] for r in refs}}
        for n, (original, _, ref, _) in enumerate(refs):
            word = words[original]
            if word is None:
                continue
            factor = float(np.clip(ref.shape[1]/word.shape[1], .8, 1.25))
            scores[n, j] = iou(ref, stretch(word, factor))
            scales[n, j] = factor
    exhaustive_seconds = time.perf_counter() - start
    rows = []
    for n, (original, rewrite, _, target) in enumerate(refs):
        best = int(np.argmax(scores[n]))
        best_family = meta[best]["family_name"].casefold()
        def rewrite_score(j, n=n, target=target, rewrite=rewrite):
            doc, glyphs = read_atlas(atlas, meta[j]["key"])
            word = compose(doc, glyphs, rewrite)
            return iou(target, stretch(word, scales[n, j])) if word is not None else 0.0
        base = rewrite_score(best)
        methods = {}
        for size in SIZES:
            subset = [int(j) for j in rankings[n][:size] if np.isfinite(scores[n, j])]
            chosen = max(subset, key=lambda j: scores[n, j])
            families = {meta[j]["family_name"].casefold() for j in subset}
            methods[str(size)] = {"pixel_recall": best in subset, "family_recall": best_family in families,
                                  "distinct_families": len(families), "rewrite_iou": rewrite_score(chosen)}
        rows.append({"family": meta[ids[n]]["family_name"], "original": original, "rewrite": rewrite,
                     "pixel_rewrite": base, "pixel_retrieval_rank": int(np.flatnonzero(rankings[n] == best)[0])+1,
                     "methods": methods})
    summary = {}
    baseline = np.array([r["pixel_rewrite"] for r in rows])
    rng = np.random.default_rng(seed)
    for size in SIZES:
        delta = np.array([r["methods"][str(size)]["rewrite_iou"] for r in rows]) - baseline
        boot = delta[rng.integers(0, len(delta), (2000, len(delta)))].mean(axis=1)
        summary[str(size)] = {"pixel_recall": float(np.mean([r["methods"][str(size)]["pixel_recall"] for r in rows])),
                              "family_recall": float(np.mean([r["methods"][str(size)]["family_recall"] for r in rows])),
                              "mean_distinct_families": float(np.mean([r["methods"][str(size)]["distinct_families"] for r in rows])),
                              "rewrite_iou": float(baseline.mean()+delta.mean()),
                              "delta": float(delta.mean()), "interval_95pct": np.quantile(boot, [.025, .975]).tolist()}
    return {"seed": seed, "queries": queries, "catalog_styles": len(meta)-len(excluded),
            "pixel_rewrite": float(baseline.mean()), "methods": summary,
            "retrieval_seconds": retrieval_seconds, "exhaustive_original_seconds": exhaustive_seconds,
            "cases": rows, "notes": "All styles in query families excluded. Source families are fresh. "
            "Missing rewrite glyphs score zero. Timing includes catalog reading in exhaustive scoring "
            "and excludes index loading in retrieval. "
            "Atlas spacing is approximate. The sample is exploratory."}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("atlas", type=Path)
    p.add_argument("index", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--queries", type=int, default=16)
    args = p.parse_args()
    result = evaluate(args.atlas, args.index, args.queries)
    args.output.write_text(json.dumps(result, indent=2))
    print(json.dumps({k: v for k, v in result.items() if k != "cases"}, indent=2))


if __name__ == "__main__":
    main()
