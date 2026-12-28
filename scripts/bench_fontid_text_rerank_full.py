"""Evaluate text-template reranking within the full shipped FontID catalog.

Only locally available font files can be reranked. Uncovered family slots keep
their original positions. Queries are synthetic and have known transcriptions.
"""
import argparse
import json
from pathlib import Path
import time

import numpy as np

from scripts.bench_fontid_robustness import family_split, font_info, normalize, select_fonts
from scripts.bench_fontid_text_rerank import (
    ENCODINGS, HEIGHTS, WORDS, canonical, load_families, native_word, rerank, summarize,
)
from scripts.train_fontid_lowres_pilot import render, windows
from scripts.evaluate_fontid_independent import GALLERY_WORDS


def reorder_covered(order, query, templates):
    """Leave slots without a renderable local font untouched."""
    slots = [i for i, family in enumerate(order) if templates.get(int(family)) is not None]
    reordered = rerank([order[i] for i in slots], query, templates) if slots else []
    result = list(map(int, order))
    for slot, family in zip(slots, reordered):
        result[slot] = family
    return result


def run(args):
    import onnxruntime as ort

    fresh, _ = load_families(args)
    info = json.loads((args.index / "index.json").read_text())
    style_names = [normalize(s["family_name"]) for s in info["styles"]]
    names, ids = np.unique(style_names + [n for n, _ in fresh], return_inverse=True)
    if len(names) != len(set(style_names)) + len(fresh):
        raise ValueError("Fresh families overlap the shipped index")
    base = np.fromfile(args.index / "index.f16.bin", np.float16).reshape(len(style_names), info["dim"]).astype(np.float32)
    base /= np.maximum(np.linalg.norm(base, axis=1, keepdims=True), 1e-12)
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 4
    model = ort.InferenceSession(str(args.index / "embedder.onnx"), opts, providers=["CPUExecutionProvider"])

    def embed(gray):
        batch = windows(gray).astype(np.float32) / 127.5 - 1
        v = model.run(["embedding"], {"image": batch})[0].mean(0)
        return v / max(float(np.linalg.norm(v)), 1e-12)

    extra = []
    for _, path in fresh:
        v = np.stack([embed(render(path, word)) for word in GALLERY_WORDS]).mean(0)
        extra.append(v / max(float(np.linalg.norm(v)), 1e-12))
    vectors = np.concatenate([base, np.stack(extra)])
    lookup = {n: i for i, n in enumerate(names)}
    # A single local regular face represents each family. Other styles in
    # that family may be a poor match, so this is a family-level diagnostic.
    pool = select_fonts(args.font_root.parent, set(style_names), len(set(style_names)), args.seed)
    needed = set(map(ord, "".join(WORDS)))
    local = {lookup[n]: p for n, p in pool if n in lookup and needed <= font_info(p)[1]}
    local.update({lookup[n]: p for n, p in fresh if needed <= font_info(p)[1]})
    templates = {}
    rows = []
    for family, path in fresh:
        for word in WORDS:
            for height in HEIGHTS:
                for encoding in ENCODINGS:
                    gray = native_word(path, word, height, encoding)
                    scores = np.einsum("nd,d->n", vectors, embed(gray))
                    if not np.isfinite(scores).all():
                        raise ValueError("Non-finite scores")
                    best = np.full(len(names), -np.inf, dtype=np.float32)
                    np.maximum.at(best, ids, scores)
                    order = np.argsort(-best, kind="stable")
                    short = order[:args.shortlist]
                    key = (word, height, encoding)
                    if key not in templates:
                        rendered = {}
                        for idx, p in local.items():
                            try:
                                rendered[idx] = canonical(native_word(p, word, height, encoding, True))
                            except (ValueError, OSError):
                                continue
                        templates[key] = rendered
                    ranked = reorder_covered(short, canonical(gray), templates[key])
                    target = lookup[family]
                    rank = int(np.flatnonzero(order == target)[0]) + 1
                    new_rank = ranked.index(target) + 1 if target in ranked else 10**9
                    rows.append({"family": family, "word": word, "height": height, "encoding": encoding,
                                 "split": family_split(family, args.seed), "baseline_top1": rank == 1,
                                 "baseline_top5": rank <= 5, "shortlist": rank <= args.shortlist,
                                 "rerank_top1": new_rank == 1, "rerank_top5": new_rank <= 5,
                                 "covered_slots": sum(int(i) in templates[key] for i in short)})
    test = [r for r in rows if r["split"] == "test"]
    return {"scope": "Exploratory synthetic known-text test. Full shipped index plus fresh-family "
                     "original-encoder prototypes. Only local regular faces are reranked, in their "
                     "existing slots. No OCR, real-logo or browser latency measurement.",
            "gallery_families": len(names), "local_families": len(local), "query_families": len(fresh),
            "shortlist_size": args.shortlist, "mean_test_covered_slots":
                float(np.mean([r["covered_slots"] for r in test])),
            "test": summarize(test, args.seed), "test_by_height": {
                str(h): summarize([r for r in test if r["height"] == h], args.seed) for h in HEIGHTS},
            "test_by_encoding": {e: summarize([r for r in test if r["encoding"] == e], args.seed) for e in ENCODINGS},
            "rows": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("index", "font-root", "manifest", "output"):
        parser.add_argument("--" + arg, type=Path, required=True)
    parser.add_argument("--distractors", type=int, default=120, help=argparse.SUPPRESS)
    parser.add_argument("--shortlist", type=int, default=20)
    parser.add_argument("--seed", type=int, default=714)
    args = parser.parse_args()
    if args.shortlist < 5:
        parser.error("shortlist must be at least five")
    start = time.perf_counter()
    result = run(args)
    result["seconds"] = time.perf_counter() - start
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k != "rows"}, indent=2))
