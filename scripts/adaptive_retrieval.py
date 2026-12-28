"""Expand a glyph shortlist when text fit is weak or ambiguous."""
import argparse
import json
from pathlib import Path

import numpy as np


def select(ranking, families, score_batch, policy):
    """Score successive prefixes. The callback receives only newly added indices."""
    stages = policy["stages"]
    if not stages or any(s < 1 for s in stages) or stages != sorted(set(stages)):
        raise ValueError("Stages must be positive and strictly increasing")
    if not len(ranking):
        return [], {"scored": 0, "reason": "empty", "margin": 0.0}
    scored, cursor, margin = [], 0, 0.
    limits = sorted({min(s, len(ranking)) for s in stages} | {len(ranking)})
    for limit in limits:
        batch = ranking[cursor:limit]
        values = score_batch(batch)
        if len(values) != len(batch):
            raise ValueError("Score count differs from candidate count")
        scored.extend((int(i), float(s)) for i, s in zip(batch, values) if np.isfinite(s))
        cursor = limit
        scored.sort(key=lambda item: (-item[1], item[0]))
        best = scored[0][1] if scored else -np.inf
        first_family = families[scored[0][0]] if scored else None
        second = next((s for i, s in scored if families[i] != first_family), -np.inf)
        margin = float(best - second) if np.isfinite(second) else 0.
        if cursor == len(ranking):
            return scored, {"scored": cursor, "reason": "exhausted", "margin": margin}
        if best >= policy["min_score"] and margin >= policy["min_margin"]:
            return scored, {"scored": cursor, "reason": "fit", "margin": margin}
    raise RuntimeError("Unreachable")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("atlas", type=Path)
    p.add_argument("name")
    p.add_argument("index", type=Path)
    p.add_argument("candidate_atlas", type=Path)
    p.add_argument("text")
    p.add_argument("policy", type=Path)
    p.add_argument("--top", type=int, default=3)
    args = p.parse_args()
    from scripts.bench_typographic_space import compose, iou, stretch
    from scripts.compact_glyph_space import search
    from scripts.font_shape_finder import read_atlas
    from scripts.typographic_space import resolve_key

    if args.top < 1:
        p.error("--top must be positive")
    doc, glyphs = read_atlas(args.atlas, resolve_key(args.atlas, args.name))
    ref = compose(doc, glyphs, args.text)
    if ref is None:
        p.error("Reference lacks characters in the requested text")
    candidates = search(args.atlas, args.name, args.index, 10**9)
    families = [r["family_name"].casefold() for r in candidates]
    details = {}
    def score_batch(indices):
        scores = []
        for i in indices:
            cd, cg = read_atlas(args.candidate_atlas, candidates[i]["key"])
            image = compose(cd, cg, args.text)
            if image is None:
                scores.append(-np.inf)
                continue
            scale = float(np.clip(ref.shape[1] / image.shape[1], .8, 1.25))
            scores.append(iou(ref, stretch(image, scale)))
            details[int(i)] = scale
        return scores
    ranked, info = select(range(len(candidates)), families, score_batch, json.loads(args.policy.read_text()))
    results, seen = [], set()
    for i, score in ranked:
        if families[i] in seen:
            continue
        seen.add(families[i])
        results.append({**candidates[i], "text_iou": score, "estimated_horizontal_scale": details[i]})
        if len(results) == args.top:
            break
    print(json.dumps({"search": info, "alternatives": results}, indent=2))


if __name__ == "__main__":
    main()
