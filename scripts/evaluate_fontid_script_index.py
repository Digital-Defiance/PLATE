"""Evaluate full available script shards against the shipped FontID index."""
import argparse
from collections import defaultdict
import json
from pathlib import Path

import numpy as np
from PIL import Image

from scripts.bench_fontid_robustness import normalize
from scripts.build_fontid_script_index import digest
from scripts.evaluate_fontid_unicode_extra import read_manifest
from scripts.summarize_fontid_unicode import paired_metrics
from scripts.train_fontid_lowres_pilot import augment, embed_batches, make_model, verify_index_encoder, windows


def load_shards(directory, index):
    manifest = json.loads((directory / "manifest.json").read_text())
    if (manifest["version"] != 1 or manifest["words_per_style"] != 2 or manifest["dim"] != index["dim"]):
        raise ValueError("Incompatible reference manifest")
    shards = {}
    for group, entry in manifest["groups"].items():
        if entry["file"] != group + ".f16.bin" or "/" in group or "\\" in group:
            raise ValueError("Invalid shard path")
        styles = entry["style_indices"]
        if len(set(styles)) != len(styles) or any(i < 0 or i >= len(index["styles"]) for i in styles):
            raise ValueError("Invalid style indices")
        vectors = np.fromfile(directory / entry["file"], dtype="<f2").astype(np.float32)
        vectors = vectors.reshape(len(styles), 2, index["dim"])
        vectors /= np.maximum(np.linalg.norm(vectors, axis=2, keepdims=True), 1e-12)
        shards[group] = (styles, vectors)
    return manifest, shards


def summarize(rows):
    report = {}
    for (split, group, condition), subset in group_rows(rows).items():
        covered = [r for r in subset if r["reference_rank"] is not None]
        item = {"queries": len(subset), "covered": len(covered),
                "fixed_full_top1": sum(r["fixed_full_rank"] <= 1 for r in subset) / len(subset),
                "fixed_full_top5": sum(r["fixed_full_rank"] <= 5 for r in subset) / len(subset)}
        if covered:
            paired = [{**r, "baseline_rank": r["fixed_covered_rank"], "pilot_rank": r["reference_rank"]}
                      for r in covered]
            item["paired"] = paired_metrics(paired)
        report[f"{split}/{group}/{condition}"] = item
    return report


def group_rows(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[(row["split"], row["group"], row["condition"])].append(row)
        groups[(row["split"], "all", row["condition"])].append(row)
    return groups


def run(args):
    import torch

    torch.set_num_threads(4)
    info = json.loads((args.index / "index.json").read_text())
    manifest, shards = load_shards(args.references, info)
    if (manifest["index_sha256"] != digest(args.index / "index.json") or
            manifest["encoder_sha256"] != digest(args.index / "embedder.onnx")):
        raise ValueError("Reference index does not match encoder")
    checkpoint = torch.load(args.checkpoint, map_location="cpu", weights_only=True)
    model = make_model(checkpoint["config"])
    model.load_state_dict(checkpoint["embedder"])
    del checkpoint
    error = verify_index_encoder(model, args.index)
    model.to(args.device).eval()
    names = [normalize(s["family_name"]) for s in info["styles"]]
    families, ids = np.unique(names, return_inverse=True)
    family_ids = {f: i for i, f in enumerate(families)}
    fixed = np.fromfile(args.index / "index.f16.bin", dtype="<f2").reshape(len(names), info["dim"]).astype(np.float32)
    fixed /= np.maximum(np.linalg.norm(fixed, axis=1, keepdims=True), 1e-12)
    queries = []
    inputs = []
    rng = np.random.default_rng(714)
    for label, path, original in (("original_holdout", args.original, True), ("reserved", args.reserved, False)):
        for row in read_manifest(path):
            if row["size_px"] != 72 or (original and row["split"] == "train"):
                continue
            if row["group"] not in shards:
                continue
            family = normalize(row["family"])
            if family not in family_ids:
                raise ValueError("Query family missing from index")
            with Image.open(path.parent / row["image"]) as image:
                gray = np.array(image.convert("L"))
            for condition in ("clean", "jpeg", "tiny"):
                inputs.append(windows(augment(gray, condition, rng)))
                queries.append({"split": label, "group": row["group"], "family": family,
                                "text": row["text"], "condition": condition})
    if not queries:
        raise ValueError("No queries")
    vectors = embed_batches(model, inputs, args.device).numpy()
    rows = []
    for query, vector in zip(queries, vectors):
        target = family_ids[query["family"]]
        scores = np.full(len(families), -np.inf, np.float32)
        np.maximum.at(scores, ids, fixed @ vector)
        order = np.argsort(-scores, kind="stable")
        full_rank = int(np.flatnonzero(order == target)[0]) + 1
        styles, refs = shards[query["group"]]
        ref_ids = ids[styles]
        covered = np.unique(ref_ids)
        fixed_rank = reference_rank = None
        if target in covered:
            fixed_order = covered[np.argsort(-scores[covered], kind="stable")]
            fixed_rank = int(np.flatnonzero(fixed_order == target)[0]) + 1
            ref_scores = np.full(len(families), -np.inf, np.float32)
            np.maximum.at(ref_scores, ref_ids, (refs @ vector).max(axis=1))
            ref_order = covered[np.argsort(-ref_scores[covered], kind="stable")]
            reference_rank = int(np.flatnonzero(ref_order == target)[0]) + 1
        rows.append({**query, "fixed_full_rank": full_rank, "fixed_covered_rank": fixed_rank,
                     "reference_rank": reference_rank, "reference_candidates": len(covered)})
    args.out.mkdir(parents=True, exist_ok=False)
    report = {"encoder_onnx_max_error": error, "summary": summarize(rows),
              "scope": "Synthetic shaped text, known script. Paired comparison restricts both methods to "
                       "families with references in that script. Fixed-full ranks use all indexed families. "
                       "References contain one face per family. Distortions and words are correlated."}
    (args.out / "results.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n")
    (args.out / "summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({k: v for k, v in report["summary"].items() if "/all/" in k}, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("checkpoint", "index", "references", "original", "reserved", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--device", choices=("mps", "cpu"), default="mps")
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Output directory must be new")
    run(args)


if __name__ == "__main__":
    main()
