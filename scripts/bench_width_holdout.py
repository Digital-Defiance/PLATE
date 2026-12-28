"""Evaluate crop width retrieval on held out families against exhaustive fits."""
import argparse
import json
import random
import time
from pathlib import Path

import numpy as np

from scripts.bench_adaptive_retrieval import fresh_families
from scripts.bench_crop_width_rhythm import (
    aligned_widths,
    component_widths,
    degrade_ink,
    merge_shortlists,
    width_rhythm_scores,
)
from scripts.bench_real_adaptive import coarse_word, fit_score, normalize_height, tight
from scripts.bench_typographic_space import WORDS, compose
from scripts.compact_glyph_space import decode
from scripts.font_shape_finder import read_atlas


def paired_summary(rows, seed):
    """Bootstrap paired family differences within one condition."""
    rng = np.random.default_rng(seed)
    result = {}
    for metric in ("hit", "regret", "clean_fit"):
        delta = np.asarray([row["methods"]["combined"][metric] - row["methods"]["glyph_equal_cost"][metric]
                            for row in rows], dtype=float)
        samples = delta[rng.integers(0, len(delta), (2000, len(delta)))].mean(axis=1)
        result[metric] = {"delta": float(delta.mean()), "interval_95pct": np.quantile(samples, [.025, .975]).tolist()}
    return result


def evaluate(atlas, index, queries=32, candidates=256, seed=5603, glyph_top=30, width_top=75,
             all_styles=False):
    if min(queries, candidates, glyph_top, width_top) < 1:
        raise ValueError("Split sizes and shortlist sizes must be positive")
    meta = json.loads((index / "styles.json").read_text())
    schema = json.loads((index / "schema.json").read_text())
    with np.load(index / "glyphs.npz") as data:
        masks, widths = decode(data["packed"]), data["widths"]
    by_family = {}
    for i, row in enumerate(meta):
        by_family.setdefault(row["family_name"].casefold(), []).append(i)
    sources = fresh_families(meta, seed)[:queries]
    pool = sorted(set(by_family) - set(sources))
    random.Random(seed + 1).shuffle(pool)
    if len(sources) < queries or len(pool) < candidates:
        raise ValueError("Insufficient distinct families")

    def representative(family):
        return min(by_family[family], key=lambda i: ("regular" not in meta[i]["style_name"].casefold(), meta[i]["key"]))

    candidate_ids = ([i for f in pool[:candidates] for i in by_family[f]] if all_styles
                     else [representative(f) for f in pool[:candidates]])
    catalog = [read_atlas(atlas, meta[i]["key"]) for i in candidate_ids]
    rows = []
    start = time.perf_counter()
    for source_number, family in enumerate(sources):
        text = WORDS[source_number % len(WORDS)][0]
        doc, glyphs = read_atlas(atlas, meta[representative(family)]["key"])
        # Different spacing from the candidate renderer simulates a wordmark crop.
        doc = {**doc, "track": float(doc.get("track") or 4) + .025 * float(doc["band"]["cap"])}
        source = compose(doc, glyphs, text)
        if source is None:
            continue
        clean = normalize_height(source)
        words = [compose(cd, cg, text) for cd, cg in catalog]
        for condition in ("clean", "half"):
            image = tight(degrade_ink(tight(source), condition))
            if image is None:
                continue
            query = normalize_height(image)
            scores = np.array([fit_score(query, word)[0] if word is not None else -np.inf for word in words])
            if not np.isfinite(scores).any():
                continue
            glyph_scores = []
            for i in candidate_ids:
                word = coarse_word(masks[i], widths[i], text, schema["height"], schema["width"])
                glyph_scores.append(fit_score(query, word)[0] if word is not None else -np.inf)
            glyph_scores = np.asarray(glyph_scores)
            glyph_order = np.argsort(-glyph_scores, kind="stable")
            glyph_order = [int(i) for i in glyph_order if np.isfinite(glyph_scores[i]) and np.isfinite(scores[i])]
            if not glyph_order:
                continue
            observed, _ = component_widths(image, text)
            if observed is None:
                observed, _ = aligned_widths(image, text, widths)
            if observed is not None:
                width_scores = width_rhythm_scores(widths[candidate_ids], text, observed)
                width_order = [int(i) for i in np.argsort(width_scores, kind="stable")
                               if np.isfinite(width_scores[i]) and np.isfinite(scores[i])]
            else:
                width_order = []
            combined = merge_shortlists(glyph_order, width_order, glyph_top, width_top)
            equal_cost = list(map(int, glyph_order[:len(combined)]))
            oracle = float(scores.max())
            methods = {}
            for name, subset in (("glyph", glyph_order[:glyph_top]), ("combined", combined),
                                 ("glyph_equal_cost", equal_cost)):
                chosen = max(subset, key=lambda j: (scores[j], -int(j)))
                methods[name] = {"cost": len(subset), "hit": bool(scores[chosen] >= oracle - 1e-8),
                                 "regret": float(oracle - scores[chosen]),
                                 "clean_fit": float(fit_score(clean, words[chosen])[0])}
            rows.append({"family": family, "text": text, "condition": condition,
                         "width_available": observed is not None, "oracle_fit": oracle, "methods": methods})
    if not rows:
        raise ValueError("No evaluable queries")
    summary, paired = {}, {}
    for condition in ("clean", "half"):
        group = [r for r in rows if r["condition"] == condition]
        if group:
            paired[condition] = paired_summary(group, seed)
            summary[condition] = {
                method: {metric: float(np.mean([r["methods"][method][metric] for r in group]))
                         for metric in ("cost", "hit", "regret", "clean_fit")}
                for method in ("glyph", "combined", "glyph_equal_cost")
            }
    return {"seed": seed, "query_families": len({row["family"] for row in rows}),
            "query_conditions": len(rows), "candidate_families": candidates, "candidate_styles": len(candidate_ids),
            "glyph_top": glyph_top, "width_top": width_top, "summary": summary, "paired": paired,
            "cases": rows, "seconds": time.perf_counter() - start,
            "notes": "Source families are excluded. Synthetic atlas crops "
                     "and approximate spacing limit transfer to real wordmarks. Cost counts exact fits."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("atlas", "index", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--queries", type=int, default=32)
    parser.add_argument("--candidates", type=int, default=256)
    parser.add_argument("--seed", type=int, default=5603)
    parser.add_argument("--glyph-top", type=int, default=30)
    parser.add_argument("--width-top", type=int, default=75)
    parser.add_argument("--all-styles", action="store_true", help="Include all styles of each candidate family")
    args = parser.parse_args()
    report = evaluate(args.atlas, args.index, args.queries, args.candidates, args.seed,
                      args.glyph_top, args.width_top, args.all_styles)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report["summary"], indent=2))


if __name__ == "__main__":
    main()
