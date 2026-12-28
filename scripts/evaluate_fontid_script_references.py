"""Test script-specific reference embeddings against the shipped Latin index.

The same family candidates and held-out queries are used for every method.
Reference words come from the training corpus, including reserved families.
"""
import argparse
from collections import defaultdict
import json
from pathlib import Path

import numpy as np
from PIL import Image

from scripts.bench_fontid_robustness import normalize
from scripts.evaluate_fontid_unicode_extra import read_manifest
from scripts.summarize_fontid_unicode import paired_metrics
from scripts.train_fontid_lowres_pilot import embed_batches, make_model, verify_index_encoder, windows


def ranks(scores, ids, count, target):
    best = np.full(count, -np.inf, dtype=np.float32)
    np.maximum.at(best, ids, scores)
    return int(np.flatnonzero(np.argsort(-best, kind="stable") == target)[0]) + 1


def run(args):
    import torch

    torch.set_num_threads(4)
    ckpt = torch.load(args.checkpoint, map_location="cpu", weights_only=True)
    config = ckpt["config"]
    held = {normalize(n) for n in ckpt["holdout_families"]}
    baseline = make_model(config)
    baseline.load_state_dict(ckpt["embedder"])
    del ckpt
    error = verify_index_encoder(baseline, args.index)
    pilot = make_model(config)
    candidate = torch.load(args.pilot, map_location="cpu", weights_only=True)
    if candidate["config"] != config:
        raise ValueError("Model configurations differ")
    reserved = set(candidate["reserved_families"])
    pilot.load_state_dict(candidate["embedder"])
    del candidate
    baseline.to(args.device).eval()
    pilot.to(args.device).eval()
    info = json.loads((args.index / "index.json").read_text())
    names = np.array([normalize(s["family_name"]) for s in info["styles"]])
    fixed = np.fromfile(args.index / "index.f16.bin", np.float16).reshape(len(names), info["dim"]).astype(np.float32)
    fixed /= np.maximum(np.linalg.norm(fixed, axis=1, keepdims=True), 1e-12)
    refs = [r for r in read_manifest(args.references) if r["split"] == "train" and r["size_px"] == 72]
    queries = read_manifest(args.queries)
    if not queries or any(normalize(r["family"]) not in reserved or normalize(r["family"]) in held for r in queries):
        raise ValueError("Queries must be reserved pilot families")
    texts = {(normalize(r["family"]), r["group"], r["text"]) for r in refs}
    if any((normalize(r["family"]), r["group"], r["text"]) in texts for r in queries):
        raise ValueError("Reference and query words overlap")

    def inputs(rows, manifest):
        out = []
        for row in rows:
            with Image.open(manifest.parent / row["image"]) as image:
                out.append(windows(np.array(image.convert("L"))))
        return out

    reference_inputs = inputs(refs, args.references)
    query_inputs = inputs(queries, args.queries)
    old_refs = embed_batches(baseline, reference_inputs, args.device).numpy()
    new_refs = embed_batches(pilot, reference_inputs, args.device).numpy()
    old_queries = embed_batches(baseline, query_inputs, args.device).numpy()
    new_queries = embed_batches(pilot, query_inputs, args.device).numpy()
    groups = defaultdict(list)
    for i, row in enumerate(refs):
        groups[row["group"]].append(i)
    results = []
    for group, positions in sorted(groups.items()):
        ref_names = [normalize(refs[i]["family"]) for i in positions]
        families, ref_ids = np.unique(ref_names, return_inverse=True)
        family_ids = {name: i for i, name in enumerate(families)}
        style_positions = np.flatnonzero(np.isin(names, families))
        style_ids = np.array([family_ids[names[i]] for i in style_positions])
        style_vectors = fixed[style_positions]
        for i, row in enumerate(queries):
            if row["group"] != group:
                continue
            target = family_ids.get(normalize(row["family"]))
            if target is None:
                continue
            results.append({**row, "candidates": len(families),
                            "fixed_rank": ranks(style_vectors @ old_queries[i], style_ids, len(families), target),
                            "baseline_reference_rank": ranks(old_refs[positions] @ old_queries[i], ref_ids, len(families), target),
                            "pilot_reference_rank": ranks(new_refs[positions] @ new_queries[i], ref_ids, len(families), target)})
    def compare(rows, key):
        return paired_metrics([{**r, "baseline_rank": r["fixed_rank"], "pilot_rank": r[key]} for r in rows])
    def stats(rows):
        return {key: compare(rows, key) for key in ("baseline_reference_rank", "pilot_reference_rank")}
    reference_comparison = paired_metrics([
        {**r, "baseline_rank": r["baseline_reference_rank"], "pilot_rank": r["pilot_reference_rank"]}
        for r in results
    ])
    report = {"checkpoint_onnx_max_error": error, "overall": stats(results),
              "baseline_vs_pilot_references": reference_comparison,
              "groups": {g: stats([r for r in results if r["group"] == g])
                         for g in sorted({r["group"] for r in results})},
              "scope": "Candidates are restricted to families with reference words in each group. "
                       "Fixed index uses all styles for those families. Reference indexes use one regular face "
                       "and two words per family per group. Synthetic queries; script group is known."}
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n")
    (args.out / "summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report["overall"], indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("checkpoint", "pilot", "index", "references", "queries", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--device", choices=("mps", "cpu"), default="mps")
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Output directory must be new")
    run(args)


if __name__ == "__main__":
    main()
