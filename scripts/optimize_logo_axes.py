"""Optimize Google/OFL variable-font axes against verified Adobe atlas keys.

Reads the ``top_adobe_matches[0].atlas_key`` from ``logo_to_opensource.py``
result JSON files and runs ``search_variable_space.search`` on each target.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import time

import numpy as np

from scripts.fit_variable_space import optimize
from scripts.font_shape_finder import read_atlas
from scripts.logo_to_opensource import _dedup_and_filter_candidates
from scripts.typographic_space import FEATURES, describe, distances


def _load_categories(catalog_path: Path) -> dict:
    if not catalog_path or not catalog_path.exists():
        return {}
    return {
        entry["family"].casefold(): entry.get("category", "")
        for entry in json.loads(catalog_path.read_text())
    }


def search_dedup(target_vec, index: Path, top: int = 3, shortlist: int = 8,
                 evaluations: int = 60, layout_weight: float = 0.5,
                 flare_gate: bool = True, dedup_tol: float = 0.012,
                 categories: dict = None):
    if json.loads((index / "features.json").read_text()) != FEATURES:
        raise ValueError("Descriptor schema mismatch")
    fonts = json.loads((index / "fonts.json").read_text())
    with np.load(index / "vectors.npz") as data:
        vectors, scale = data["vectors"], data["scale"]
    total, _, _ = distances(target_vec, vectors, scale, layout_weight)
    raw_order = np.argsort(total, kind="stable")
    flare_idx = FEATURES.index("terminal_flare")
    q_flare = float(target_vec[flare_idx]) if np.isfinite(target_vec[flare_idx]) else None
    prefer_serif = categories and q_flare is not None and q_flare >= 1.05
    var_names = [f.get("family", "") for f in fonts]
    if prefer_serif:
        serif_order = [
            int(i) for i in raw_order
            if np.isfinite(total[i]) and categories.get(fonts[int(i)]["family"].casefold()) == "Serif"
        ]
        finite_order = np.array(serif_order or [int(i) for i in raw_order if np.isfinite(total[i])], dtype=np.int64)
        picked = _dedup_and_filter_candidates(
            finite_order,
            vectors,
            target_vec,
            top=shortlist,
            flare_gate=False,
            dedup_tol=dedup_tol,
            names=var_names,
        )
    else:
        finite_order = np.array([int(i) for i in raw_order if np.isfinite(total[i])], dtype=np.int64)
        picked = _dedup_and_filter_candidates(
            finite_order,
            vectors,
            target_vec,
            top=shortlist,
            flare_gate=flare_gate,
            dedup_tol=dedup_tol,
            names=var_names,
        )
    results = []
    for i in picked:
        fitted = optimize(fonts[i]["path"], target_vec, scale,
                          max_evaluations=evaluations, layout_weight=layout_weight)
        results.append({**fonts[i], "initial_distance": float(total[i]), **fitted})
    return sorted(results, key=lambda r: r["score"])[:top]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--atlas-dir", type=Path, required=True, help="Directory containing <key>.json + .g.png")
    p.add_argument("--variable-space", type=Path, required=True)
    p.add_argument("--results", type=Path, action="append", required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--top", type=int, default=3)
    p.add_argument("--shortlist", type=int, default=8)
    p.add_argument("--evaluations", type=int, default=60)
    p.add_argument("--layout-weight", type=float, default=0.5)
    p.add_argument("--catalog", type=Path, help="Optional google-catalog.json for Serif category gating")
    args = p.parse_args()
    categories = _load_categories(args.catalog) if args.catalog else {}

    t0 = time.perf_counter()
    cases = []
    for rpath in args.results:
        data = json.loads(rpath.read_text())
        for c in data.get("cases", []):
            matches = c.get("top_adobe_matches", [])
            if not matches:
                continue
            top = matches[0]
            doc, glyphs = read_atlas(args.atlas_dir, top["atlas_key"])
            target_vec = describe(doc, glyphs)
            hits = search_dedup(
                target_vec,
                args.variable_space,
                top=args.top,
                shortlist=args.shortlist,
                evaluations=args.evaluations,
                layout_weight=args.layout_weight,
                categories=categories,
            )
            cases.append({
                "case": c["case"],
                "text": c["text"],
                "adobe_family": top["family_name"],
                "adobe_style": top["style_name"],
                "adobe_key": top["atlas_key"],
                "adobe_fit": top["score"],
                "optimized_variable_matches": hits,
            })
            best = hits[0] if hits else {}
            print(
                f"{c['case']:24s} -> {best.get('family', 'none'):22s} "
                f"init={best.get('initial_distance', 0):.3f} opt={best.get('score', 0):.3f}",
                flush=True,
            )

    report = {
        "variable_space": str(args.variable_space),
        "shortlist": args.shortlist,
        "evaluations": args.evaluations,
        "layout_weight": args.layout_weight,
        "seconds": round(time.perf_counter() - t0, 2),
        "cases": cases,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n")
    print(f"Saved {args.out} in {report['seconds']}s")


if __name__ == "__main__":
    main()
