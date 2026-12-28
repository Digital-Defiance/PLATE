"""Calibrate adaptive search on development families and evaluate fresh families."""
import argparse
import json
import random
import time
from pathlib import Path

import numpy as np

from scripts.adaptive_retrieval import select
from scripts.bench_typographic_space import compose, iou, stretch
from scripts.compact_glyph_space import distances, encode
from scripts.font_shape_finder import describe, read_atlas

DEV = [
    ("Amber Bridge", "Amber Gardens"), ("Silver Workshop", "Silver Supply"),
    ("North Ledger", "North Journal"), ("Cedar House", "Cedar Studio"),
    ("Open Compass", "Open Harbor"), ("Copper Press", "Copper Editions"),
]
TEST = [
    ("Willow Market", "Willow District"), ("Blue Orchard", "Blue Valley"),
    ("Stone Assembly", "Stone Society"), ("West Lantern", "West Signal"),
    ("River Foundry", "River Works"), ("Quiet Beacon", "Quiet Garden"),
]


def fresh_families(meta, seed):
    names = sorted({m["family_name"].casefold() for m in meta})
    random.Random(42).shuffle(names)
    names = names[320:]
    random.Random(137).shuffle(names)
    names = names[384:]
    random.Random(2718).shuffle(names)
    names = names[384:]
    random.Random(981).shuffle(names)
    names = names[16:]
    random.Random(seed).shuffle(names)
    return names


def calibrate(rankings, scores, families, target):
    """Choose the least expensive policy meeting development top one recall."""
    trials = []
    for threshold in (.4, .5, .6, .7, .8, .9, 1.01):
        for margin in (0., .005, .015, .03, .06, .12):
            policy = {"stages": [50, 200, 500], "min_score": threshold, "min_margin": margin}
            costs, hits = [], []
            for ranking, row in zip(rankings, scores):
                result, info = select(ranking, families, lambda ids, row=row: row[ids], policy)
                hits.append(bool(result and result[0][0] == int(np.argmax(row))))
                costs.append(info["scored"])
            recall = float(np.mean(hits))
            if recall >= target:
                trials.append((float(np.mean(costs)), -recall, threshold, margin, policy))
    if not trials:
        raise ValueError("No policy reached target recall")
    return min(trials, key=lambda x: x[:4])[-1]


def evaluate(atlas, index, development=24, heldout=32, target=.95, seed=1942):
    if development < 1 or heldout < 1 or not 0 < target <= 1:
        raise ValueError("Positive split sizes and a recall target in (0, 1] are required")
    meta = json.loads((index / "styles.json").read_text())
    schema = json.loads((index / "schema.json").read_text())
    with np.load(index / "glyphs.npz") as data:
        packed, widths = data["packed"], data["widths"]
    families = [m["family_name"].casefold() for m in meta]
    names = fresh_families(meta, seed)
    if len(names) < development + heldout:
        raise ValueError("Insufficient fresh families")
    by_family = {}
    for i, name in enumerate(families):
        by_family.setdefault(name, []).append(i)
    chosen = names[:development+heldout]
    ids = [min(by_family[n], key=lambda i: ("regular" not in meta[i]["style_name"].casefold(),
                                           meta[i]["key"])) for n in chosen]
    excluded = {i for n in chosen for i in by_family[n]}
    refs, rankings = [], []
    for n, i in enumerate(ids):
        phrases = DEV if n < development else TEST
        original, rewrite = phrases[n % len(phrases)]
        doc, glyphs = read_atlas(atlas, meta[i]["key"])
        a, b = compose(doc, glyphs, original), compose(doc, glyphs, rewrite)
        if a is None or b is None:
            raise ValueError("Source lacks required characters")
        refs.append((original, rewrite, a, b))
        shape, w = describe(doc, glyphs)
        d = distances(encode(shape, schema["height"], schema["width"]), w, packed, widths)
        d[list(excluded)] = np.inf
        ranking = np.argsort(d, kind="stable")
        rankings.append(ranking[np.isfinite(d[ranking])])

    scores = np.full((len(refs), len(meta)), -np.inf)
    scales = np.ones_like(scores)
    start = time.perf_counter()
    originals = sorted({r[0] for r in refs})
    for j, row in enumerate(meta):
        if j in excluded:
            continue
        doc, glyphs = read_atlas(atlas, row["key"])
        words = {text: compose(doc, glyphs, text) for text in originals}
        for n, (original, _, ref, _) in enumerate(refs):
            word = words[original]
            if word is None:
                continue
            scale = float(np.clip(ref.shape[1]/word.shape[1], .8, 1.25))
            scores[n, j] = iou(ref, stretch(word, scale))
            scales[n, j] = scale
    seconds = time.perf_counter() - start
    policy = calibrate(rankings[:development], scores[:development], families, target)

    def evaluate_split(start, end):
        cases = []
        for n in range(start, end):
            row, ranking = scores[n], rankings[n]
            best = int(np.argmax(row))
            original, rewrite, _, ref_new = refs[n]
            def rewrite_fit(j, rewrite=rewrite, ref_new=ref_new, n=n):
                doc, glyphs = read_atlas(atlas, meta[j]["key"])
                image = compose(doc, glyphs, rewrite)
                return iou(ref_new, stretch(image, scales[n, j])) if image is not None else 0.
            def summarize(indices, cost, row=row, best=best):
                ranked = sorted((int(i) for i in indices if np.isfinite(row[i])), key=lambda i: (-row[i], i))
                if not ranked:
                    raise ValueError("No candidate supports the original text")
                distinct, seen = [], set()
                for i in ranked:
                    if families[i] not in seen:
                        seen.add(families[i])
                        distinct.append(i)
                    if len(distinct) == 3:
                        break
                return {"key": meta[ranked[0]]["key"], "cost": cost, "hit": ranked[0] == best,
                        "families": [families[i] for i in distinct], "rewrite_iou": rewrite_fit(ranked[0])}
            full = summarize(ranking, len(ranking))
            methods = {"exhaustive": full}
            for size in (50, 200, 500):
                methods[str(size)] = summarize(ranking[:size], min(size, len(ranking)))
            result, info = select(ranking, families, lambda ix, row=row: row[ix], policy)
            adaptive = summarize([i for i, _ in result], info["scored"])
            adaptive["reason"] = info["reason"]
            methods["adaptive"] = adaptive
            for method in methods.values():
                method["top3_family_recall"] = len(set(method["families"]) & set(full["families"])) / max(1, len(full["families"]))
            cases.append({"family": families[ids[n]], "original": original, "rewrite": rewrite, "methods": methods})
        summary = {}
        baseline = np.array([r["methods"]["exhaustive"]["rewrite_iou"] for r in cases])
        rng = np.random.default_rng(seed)
        for method in ("50", "200", "500", "adaptive", "exhaustive"):
            items = [r["methods"][method] for r in cases]
            delta = np.array([r["rewrite_iou"] for r in items]) - baseline
            boot = delta[rng.integers(0, len(delta), (2000, len(delta)))].mean(axis=1)
            summary[method] = {"top1_recall": float(np.mean([r["hit"] for r in items])),
                               "top3_family_recall": float(np.mean([r["top3_family_recall"] for r in items])),
                               "mean_styles_scored": float(np.mean([r["cost"] for r in items])),
                               "rewrite_iou": float(np.mean([r["rewrite_iou"] for r in items])),
                               "rewrite_delta": float(delta.mean()),
                               "delta_interval_95pct": np.quantile(boot, [.025, .975]).tolist()}
        return {"cases": cases, "summary": summary}
    dev = evaluate_split(0, development)
    test = evaluate_split(development, development+heldout)
    return {"seed": seed, "target_development_top1_recall": target, "policy": policy,
            "development": dev, "heldout": test, "exhaustive_scoring_seconds": seconds,
            "notes": "Full catalog atlas simulation. Source families excluded. Thresholds use development "
                     "original text only. Cost counts styles scored. Rewrite text is evaluation only. "
                     "The policy is calibrated for top one recall, which may differ from top three recall."}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("atlas", type=Path)
    p.add_argument("index", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--development", type=int, default=24)
    p.add_argument("--heldout", type=int, default=32)
    p.add_argument("--target", type=float, default=.95)
    args = p.parse_args()
    report = evaluate(args.atlas, args.index, args.development, args.heldout, args.target)
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "report.json").write_text(json.dumps(report, indent=2))
    (args.output / "policy.json").write_text(json.dumps(report["policy"], indent=2))
    print(json.dumps({"policy": report["policy"], "development": report["development"]["summary"],
                      "heldout": report["heldout"]["summary"]}, indent=2))


if __name__ == "__main__":
    main()
