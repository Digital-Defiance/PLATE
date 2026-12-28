"""Measure candidate retrieval and rewrite fit on disjoint font families."""
import argparse
import json
import random
from pathlib import Path

import numpy as np

from scripts.bench_typographic_space import WORDS, compose, iou, stretch
from scripts.font_shape_finder import describe as glyph_descriptor
from scripts.font_shape_finder import distances as glyph_distances
from scripts.font_shape_finder import read_atlas
from scripts.typographic_space import distances, fit_scaler, load_index

NEW_WORDS = [
    ("Cedar Workshop", "Cedar Supply"),
    ("Moonlight Press", "Moonlight Editions"),
    ("Open Signal", "Open Circuit"),
    ("Copper Lantern", "Copper Street"),
    ("River Assembly", "River Union"),
    ("Field Museum", "Field Society"),
    ("Stone Orchard", "Stone Garden"),
    ("West Beacon", "West Harbor"),
]
SIZES = (5, 20, 50)


def order(values):
    return np.argsort(values, kind="stable")


def reciprocal_fusion(*rankings):
    scores = np.zeros(len(rankings[0]))
    for ranking in rankings:
        scores[ranking] += 1 / (20 + np.arange(len(ranking)))
    return order(-scores)


def bootstrap_delta(rows, method, seed):
    delta = np.array([r["methods"][method]["rewrite_iou"] - r["pixel"]["rewrite_iou"] for r in rows])
    rng = np.random.default_rng(seed)
    draws = delta[rng.integers(0, len(delta), size=(2000, len(delta)))].mean(axis=1)
    return {"mean": float(delta.mean()), "interval_95pct": np.quantile(draws, [.025, .975]).tolist()}


def evaluate(atlas, index, seed=137, development=32, heldout=96, candidates=256):
    vectors, _, meta = load_index(index)
    families = {}
    for i, row in enumerate(meta):
        families.setdefault(row["family_name"].casefold(), []).append(i)
    names = sorted(families)
    random.Random(42).shuffle(names)
    # Exclude every family used by the previous benchmark.
    names = names[320:]
    random.Random(seed).shuffle(names)
    if len(names) < development + heldout + candidates or candidates < max(SIZES):
        raise ValueError("Insufficient distinct families")
    def representative(name):
        return min(families[name], key=lambda i: ("regular" not in meta[i]["style_name"].casefold(), meta[i]["key"]))
    query_ids = [representative(n) for n in names[:development+heldout]]
    candidate_ids = [representative(n) for n in names[development+heldout:development+heldout+candidates]]
    _, scale = fit_scaler(vectors[candidate_ids])
    pool = [read_atlas(atlas, meta[i]["key"]) for i in candidate_ids]
    gs, gw = zip(*(glyph_descriptor(doc, glyphs) for doc, glyphs in pool))
    gs, gw = np.stack(gs), np.stack(gw)
    rows = []
    for qi, source in enumerate(query_ids):
        split = "development" if qi < development else "heldout"
        phrases = WORDS if split == "development" else NEW_WORDS
        original, rewrite = phrases[qi % len(phrases)]
        doc, glyphs = read_atlas(atlas, meta[source]["key"])
        ref, ref_new = compose(doc, glyphs, original), compose(doc, glyphs, rewrite)
        if ref is None or ref_new is None:
            continue
        descriptor = distances(vectors[source], vectors[candidate_ids], scale)[0]
        glyph = glyph_distances(glyph_descriptor(doc, glyphs), (gs, gw))[0]
        rankings = {"descriptor": order(descriptor), "glyph": order(glyph)}
        rankings["fusion"] = reciprocal_fusion(rankings["descriptor"], rankings["glyph"])
        scores = {}
        for j, (cd, cg) in enumerate(pool):
            word, new = compose(cd, cg, original), compose(cd, cg, rewrite)
            if word is None or new is None:
                continue
            factor = float(np.clip(ref.shape[1]/word.shape[1], .8, 1.25))
            scores[j] = (iou(ref, stretch(word, factor)), iou(ref_new, stretch(new, factor)))
        if not scores:
            continue
        pixel = max(scores, key=lambda j: scores[j][0])
        oracle = max(scores, key=lambda j: scores[j][1])
        def result(j, scores=scores):
            return {"key": meta[candidate_ids[j]]["key"], "original_iou": scores[j][0],
                    "rewrite_iou": scores[j][1]}
        methods = {}
        for name, ranking in rankings.items():
            for size in SIZES:
                shortlist = [int(j) for j in ranking[:size] if j in scores]
                if not shortlist:
                    continue
                chosen = max(shortlist, key=lambda j: scores[j][0])
                methods[f"{name}_{size}"] = {
                    **result(chosen), "pixel_recall": pixel in shortlist, "oracle_recall": oracle in shortlist}
        rows.append({"split": split, "family": meta[source]["family_name"], "original": original,
                     "rewrite": rewrite, "pixel": result(pixel), "oracle": result(oracle), "methods": methods})
    summary = {}
    for split in ("development", "heldout"):
        group = [r for r in rows if r["split"] == split]
        if not group:
            raise ValueError("No evaluable cases in " + split)
        methods = sorted(set.intersection(*(set(r["methods"]) for r in group)))
        summary[split] = {"cases": len(group), "pixel_rewrite": float(np.mean([r["pixel"]["rewrite_iou"] for r in group])),
                          "oracle_rewrite": float(np.mean([r["oracle"]["rewrite_iou"] for r in group])),
                          "methods": {m: {
                              "rewrite_iou": float(np.mean([r["methods"][m]["rewrite_iou"] for r in group])),
                              "pixel_recall": float(np.mean([r["methods"][m]["pixel_recall"] for r in group])),
                              "oracle_recall": float(np.mean([r["methods"][m]["oracle_recall"] for r in group])),
                              "delta_vs_pixel": bootstrap_delta(group, m, seed),
                          } for m in methods}}
    return {"seed": seed, "candidate_families": candidates, "summary": summary, "cases": rows,
            "notes": "Prior benchmark families excluded. Development and heldout sources and phrases "
                     "are disjoint. Candidate pool is shared. Retrieval uses full alphabet measurements. "
                     "Each shortlist is reranked on original word IoU. Rewrite oracle uses future text. "
                     "Atlas spacing is approximate. No weights are fitted."}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("atlas", type=Path)
    p.add_argument("index", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--seed", type=int, default=137)
    args = p.parse_args()
    report = evaluate(args.atlas, args.index, args.seed)
    args.output.write_text(json.dumps(report, indent=2))
    print(json.dumps(report["summary"], indent=2))


if __name__ == "__main__":
    main()
