"""Independent FontID retrieval evaluation using verified Google Fonts OFL files.

Run as a module with the separate FontID training environment. Requires torch,
timm, onnxruntime, fontTools, numpy, Pillow and OpenCV. No font files are copied.
The original encoder supplies all new gallery vectors, shared by all models.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import time

import numpy as np

from scripts.bench_fontid_robustness import (
    bootstrap_metrics, calibrate, family_split, fingerprints, font_info, metrics, normalize,
)
from scripts.summarize_fontid_lowres_pilot import paired_delta
from scripts.train_fontid_lowres_pilot import (
    CONDITIONS, augment, embed_batches, make_model, render, verify_index_encoder, windows,
)

GALLERY_WORDS = ("Signal", "Design", "Beacon", "Record")
QUERY_WORDS = ("Quartz", "Maple", "Orbit", "Cinder")


def git_blob_sha(path):
    data = path.read_bytes()
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def training_names(checkpoint, csv_path):
    with csv_path.open(newline="") as f:
        rows = {r["key"]: r for r in csv.DictReader(f)}
    keys = {key for group in checkpoint["class_keys"] for key in group}
    missing = keys - rows.keys()
    if missing:
        raise ValueError(f"{len(missing)} training class keys missing from source index")
    return {normalize(rows[k][field]) for k in keys for field in ("family_name", "slug")}


def collect_fonts(root, tree, excluded):
    entries = {e["path"]: e for e in tree["tree"] if e["type"] == "blob"}
    if tree.get("truncated"):
        raise ValueError("Upstream tree is truncated")
    needed = set(map(ord, "".join(GALLERY_WORDS + QUERY_WORDS)))
    found, seen = [], set()
    for folder in sorted(root.iterdir()):
        if not folder.is_dir() or normalize(folder.name) in excluded:
            continue
        license_path = folder.name + "/OFL.txt"
        if license_path not in entries:
            continue
        files = sorted((p for p in folder.iterdir() if p.suffix.lower() in (".ttf", ".otf")
                        and "italic" not in p.name.lower()),
                       key=lambda p: ("regular" not in p.name.lower(), p.name))
        for path in files:
            entry = entries.get(folder.name + "/" + path.name)
            if not entry or git_blob_sha(path) != entry["sha"]:
                continue
            try:
                family, cmap = font_info(path)
            except (OSError, ValueError, KeyError):
                continue
            if family in excluded or family in seen or not needed <= cmap:
                continue
            # Some fonts have a cmap but cannot be rendered by FreeType, or
            # deliberately contain blank glyphs (e.g. Adobe Blank).
            try:
                if any(np.count_nonzero(render(path, word) < 200) < 20
                       for word in GALLERY_WORDS + QUERY_WORDS):
                    continue
            except (OSError, ValueError):
                continue
            found.append({"family": family, "path": path, "upstream_path": folder.name + "/" + path.name,
                          "font_blob_sha": entry["sha"], "license_blob_sha": entries[license_path]["sha"]})
            seen.add(family)
            break
    return found


def rank_query(index, ids, families, vector, family):
    scores = np.einsum("nd,d->n", index, vector)
    if not np.isfinite(scores).all():
        raise ValueError("Non-finite similarity")
    best = np.full(len(families), -np.inf, dtype=np.float32)
    np.maximum.at(best, ids, scores)
    order = np.argsort(-best, kind="stable")
    where = np.flatnonzero(families[order] == family)
    if len(where) != 1:
        raise ValueError("Query family missing or duplicated in gallery")
    others = order[families[order] != family]
    return int(where[0]) + 1, float(best[order[0]] - best[order[1]]), float(best[others[0]] - best[others[1]])


def evaluate_records(records, vectors, index, ids, families, seed):
    rows = []
    for record, vector in zip(records, vectors):
        rank, margin, unknown_margin = rank_query(index, ids, families, vector, record["family"])
        common = {**record, "split": family_split(record["family"], seed), "rank": rank}
        rows.append({**common, "catalog_present": True, "correct": rank == 1, "margin": margin})
        rows.append({**common, "catalog_present": False, "correct": False, "margin": unknown_margin})
    return rows


def summarize(rows, seed, far):
    calibration = [r for r in rows if r["split"] == "calibration"]
    test = [r for r in rows if r["split"] == "test"]
    threshold = calibrate(calibration, far)
    def describe(part):
        known = [r for r in part if r["catalog_present"]]
        return {**metrics(part, threshold), "top5": sum(r["rank"] <= 5 for r in known) / max(1, len(known))}
    return {"threshold": threshold, "calibration": describe(calibration), "test": describe(test),
            "test_by_condition": {c: describe([r for r in test if r["condition"] == c]) for c in CONDITIONS},
            "test_family_bootstrap_95": bootstrap_metrics(test, threshold, "margin", seed)}


def main(args):
    import torch
    torch.set_num_threads(4)
    checkpoint = torch.load(args.checkpoint, map_location="cpu", weights_only=True)
    excluded = training_names(checkpoint, args.training_index)
    info = json.loads((args.index / "index.json").read_text())
    names = np.array([normalize(s["family_name"]) for s in info["styles"]])
    excluded.update(names)
    for path in args.exclude_report:
        report = json.loads(path.read_text())
        for key in ("train_families", "validation_families", "test_families"):
            excluded.update(map(normalize, report[key]))
    tree = json.loads(args.upstream_tree.read_text())
    selected = collect_fonts(args.font_root, tree, excluded)
    if len(selected) < 4 or len({family_split(s["family"], args.seed) for s in selected}) < 2:
        raise ValueError("Insufficient verified families for separate calibration and test")
    device = torch.device(args.device if args.device != "auto" else
                          "mps" if torch.backends.mps.is_available() else "cpu")
    config = checkpoint["config"]
    if (config["input_h"], config["input_w"]) != (96, 384):
        raise ValueError("Expected 96x384 encoder")
    original = make_model(config)
    original.load_state_dict(checkpoint["embedder"])
    del checkpoint
    error = verify_index_encoder(original, args.index)
    original.to(device).eval()
    args.out.mkdir(parents=True, exist_ok=False)
    manifest = [{k: v for k, v in s.items() if k != "path"} for s in selected]
    (args.out / "manifest.json").write_text(json.dumps({"upstream_tree_sha": tree["sha"], "families": manifest}, indent=2))
    print(f"Verified {len(selected)} families; device {device}; encoder error {error:.2g}", flush=True)

    base_index = np.fromfile(args.index / "index.f16.bin", np.float16).reshape(len(names), info["dim"]).astype(np.float32)
    base_index /= np.maximum(np.linalg.norm(base_index, axis=1, keepdims=True), 1e-12)
    gallery_groups = [windows(render(s["path"], word)) for s in selected for word in GALLERY_WORDS]
    gallery = embed_batches(original, gallery_groups, device).numpy().reshape(len(selected), len(GALLERY_WORDS), -1).mean(1)
    gallery /= np.maximum(np.linalg.norm(gallery, axis=1, keepdims=True), 1e-12)
    index = np.concatenate((base_index, gallery))
    all_names = np.concatenate((names, np.array([s["family"] for s in selected])))
    families, ids = np.unique(all_names, return_inverse=True)
    del gallery_groups
    records, groups = [], []
    rng = np.random.default_rng(args.seed)
    for s in selected:
        for word in QUERY_WORDS:
            image = render(s["path"], word)
            for condition in CONDITIONS:
                groups.append(windows(augment(image, condition, rng)))
                records.append({"family": s["family"], "word": word, "condition": condition})
    results = {}
    start = time.perf_counter()
    for label, path in [("original", None)] + [(f"pilot_{i+1}", p) for i, p in enumerate(args.pilot)]:
        if path is None:
            model = original
        else:
            pilot = torch.load(path, map_location="cpu", weights_only=True)
            if pilot["config"] != config:
                raise ValueError("Pilot architecture differs")
            model = make_model(config)
            model.load_state_dict(pilot["embedder"])
            model.to(device).eval()
        vectors = embed_batches(model, groups, device).numpy()
        rows = evaluate_records(records, vectors, index, ids, families, args.seed)
        results[label] = {"summary": summarize(rows, args.seed, args.max_false_accept), "rows": rows}
        (args.out / f"{label}.json").write_text(json.dumps(results[label], indent=2))
        print(f"{label}: {results[label]['summary']['test']}", flush=True)
        if path is not None:
            del model, pilot
    baseline = [r for r in results["original"]["rows"] if r["split"] == "test" and r["catalog_present"]]
    paired = {}
    for label, result in results.items():
        if label == "original":
            continue
        rows = [r for r in result["rows"] if r["split"] == "test" and r["catalog_present"]]
        paired[label] = {condition: paired_delta(baseline, rows, None if condition == "overall" else condition,
                                               seed=args.seed)
                         for condition in ("overall",) + CONDITIONS}
    (args.out / "paired-deltas.json").write_text(json.dumps(paired, indent=2) + "\n")
    report = {"seed": args.seed, "families": len(selected), "encoder_max_error": error,
              "index_sha256": fingerprints(args.index), "max_calibration_false_accept": args.max_false_accept,
              "gallery_words": GALLERY_WORDS, "query_words": QUERY_WORDS,
              "conditions": CONDITIONS, "seconds": time.perf_counter() - start,
              "models": {k: v["summary"] for k, v in results.items()},
              "scope": "Synthetic queries from verified OFL files absent from original training, shipped index and pilot reports. "
                       "Shared original-encoder gallery; unknowns remove the source family. Related families may remain. "
                       "No OCR or real logo evaluation."}
    (args.out / "summary.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("checkpoint", "training-index", "index", "font-root", "upstream-tree", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--exclude-report", type=Path, action="append", default=[])
    parser.add_argument("--pilot", type=Path, action="append", default=[])
    parser.add_argument("--device", default="auto")
    parser.add_argument("--seed", type=int, default=714)
    parser.add_argument("--max-false-accept", type=float, default=.05)
    main(parser.parse_args())
