"""Index variable fonts and fit a shortlist to an atlas."""
import argparse
import json
from pathlib import Path

import numpy as np

from scripts.fit_variable_space import axes, discover, optimize
from scripts.font_shape_finder import read_atlas
from scripts.typographic_space import (
    FEATURES,
    describe,
    distances,
    fit_scaler,
    resolve_key,
)


def build(root, output, limit=128, seed=17):
    if output.exists():
        raise ValueError("Output already exists")
    if limit < 1:
        raise ValueError("Limit must be positive")
    fonts = discover(root, seed, limit)
    if not fonts:
        raise ValueError("No eligible variable fonts")
    vectors = np.stack([v for _, _, v in fonts])
    _, scale = fit_scaler(vectors)
    output.mkdir(parents=True)
    np.savez(output / "vectors.npz", vectors=vectors, scale=scale)
    (output / "fonts.json").write_text(json.dumps([
        {"path": str(p), "family": family, "axes": axes(p)} for p, family, _ in fonts
    ], indent=2))
    (output / "features.json").write_text(json.dumps(FEATURES))
    return len(fonts)


def search(target, index, top=3, shortlist=8, evaluations=100, layout_weight=0.5):
    if top < 1 or shortlist < top or evaluations < 1:
        raise ValueError("Invalid search limits")
    if json.loads((index / "features.json").read_text()) != FEATURES:
        raise ValueError("Descriptor schema mismatch")
    fonts = json.loads((index / "fonts.json").read_text())
    with np.load(index / "vectors.npz") as data:
        vectors, scale = data["vectors"], data["scale"]
    total, _, _ = distances(target, vectors, scale, layout_weight)
    results = []
    for i in np.argsort(total, kind="stable")[:shortlist]:
        if not np.isfinite(total[i]):
            continue
        fitted = optimize(fonts[i]["path"], target, scale, max_evaluations=evaluations,
                          layout_weight=layout_weight)
        results.append({**fonts[i], "initial_distance": float(total[i]), **fitted})
    return sorted(results, key=lambda r: r["score"])[:top]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    b = sub.add_parser("index")
    b.add_argument("root", type=Path)
    b.add_argument("output", type=Path)
    b.add_argument("--limit", type=int, default=128)
    b.add_argument("--seed", type=int, default=17)
    m = sub.add_parser("match")
    m.add_argument("atlas", type=Path)
    m.add_argument("key")
    m.add_argument("index", type=Path)
    m.add_argument("--top", type=int, default=3)
    m.add_argument("--shortlist", type=int, default=8)
    m.add_argument("--evaluations", type=int, default=100)
    m.add_argument("--layout-weight", type=float, default=0.5)
    args = p.parse_args()
    if args.command == "index":
        print(json.dumps({"styles": build(args.root, args.output, args.limit, args.seed)}))
    else:
        doc, glyphs = read_atlas(args.atlas, resolve_key(args.atlas, args.key))
        print(json.dumps(search(describe(doc, glyphs), args.index, args.top, args.shortlist,
                                args.evaluations, args.layout_weight), indent=2))


if __name__ == "__main__":
    main()
